"""Agente ReAct de BSAA como grafo de LangGraph.

El ciclo es el clásico `decidir ⇄ actuar`:

    START → decidir ─┬→ actuar → decidir
                     └→ END (respondió, se acabó el presupuesto o hubo error)

`decidir` revisa el presupuesto y pide al LLM un `AgentStep` estructurado; si el modelo
pide una herramienta, guarda la acción en `pendiente` y `actuar` la ejecuta después.
Separar ambos nodos permite que LangGraph guarde un checkpoint antes de la acción y que
un fallo de red/LLM se pueda reanudar sin repetir herramientas ya ejecutadas.

Trazabilidad:
- cada nodo emite eventos (`on_event`) para que la CLI muestre el paso a paso;
- el estado guarda la traza completa serializable a JSON;
- cada llamada al LLM queda en `logs/llm_calls.jsonl` vía `LLMClient`/`CallLogger`;
- cada herramienta queda en `logs/tool_calls.jsonl` vía `ToolRunner`.
"""

from __future__ import annotations

import json
import operator
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from bsaa.agents.budget import AgentBudget
from bsaa.agents.react_agent import (
    AgentStep,
    EventHandler,
    describe_tools,
    format_trace,
    load_agent_prompt,
)
from bsaa.agents.trace import AgentResult, TraceStep
from bsaa.contracts.structured_output import StructuredOutputError, generate_structured
from bsaa.contracts.tool_loop import execute_tool
from bsaa.core.errors import AllProvidersFailedError

if TYPE_CHECKING:
    from langgraph.checkpoint.base import BaseCheckpointSaver
    from langgraph.checkpoint.sqlite import SqliteSaver

    from bsaa.agents.tools import ToolRunner
    from bsaa.contracts.tool_schemas import ToolSpec
    from bsaa.core.llm_client import LLMClient

CHECKPOINTS_PATH = Path("var") / "checkpoints.db"


class EstadoAgente(TypedDict):
    """Estado compartido entre nodos del grafo y persistido en cada checkpoint.

    Todos los campos deben ser serializables a JSON para que `SqliteSaver` pueda
    guardar una foto completa después de cada nodo y reanudar sin perder contexto.
    """

    pregunta: str
    historial: str
    run_id: str  # Identificador de esta ejecución; se propaga a LLMClient y ToolRunner.
    thread_id: str  # Hilo lógico del checkpointer (permite reanudar con invoke(None)).
    # `operator.add` hace que cada nodo *agregue* pasos nuevos en vez de sobrescribir.
    pasos: Annotated[list[dict], operator.add]
    # Acción elegida por `decidir` que `actuar` aún no ejecuta (checkpoint intermedio).
    pendiente: dict | None
    respuesta: str | None
    motivo: str | None


@contextmanager
def abrir_checkpointer(path: Path = CHECKPOINTS_PATH) -> Iterator[SqliteSaver]:
    """Checkpoints en SQLite: sobreviven al proceso, a diferencia de InMemorySaver."""
    from langgraph.checkpoint.sqlite import SqliteSaver

    path.parent.mkdir(parents=True, exist_ok=True)
    with SqliteSaver.from_conn_string(str(path)) as saver:
        yield saver


def paso_a_dict(step: TraceStep) -> dict:
    """Serializa un `TraceStep` para guardarlo en el estado de LangGraph."""
    return {
        "paso": step.paso.model_dump(),
        "observacion": step.observacion,
        "tokens": step.tokens,
        "cost_usd": step.cost_usd,
        "latency_ms": step.latency_ms,
    }


def dict_a_paso(data: dict) -> TraceStep:
    """Reconstruye un `TraceStep` desde el estado JSON de LangGraph."""
    return TraceStep(
        paso=AgentStep.model_validate(data["paso"]),
        observacion=data["observacion"],
        tokens=data["tokens"],
        cost_usd=data["cost_usd"],
        latency_ms=data["latency_ms"],
    )


class AgenteGrafo:
    """Orquestador ReAct sobre LangGraph con RAG como herramienta y trazabilidad por paso."""

    def __init__(
        self,
        client: LLMClient,
        tools: list[ToolSpec],
        *,
        budget: AgentBudget | None = None,
        runner: ToolRunner | None = None,
        checkpointer: BaseCheckpointSaver | None = None,
        clock: Callable[[], float] = time.monotonic,
        on_event: EventHandler | None = None,
        prompt=None,
    ) -> None:
        self.client = client
        self.tools = list(tools)
        # Índice O(1) por nombre para ejecutar herramientas cuando no hay `ToolRunner`.
        self.tools_by_name = {tool.name: tool for tool in self.tools}
        self.budget = budget or AgentBudget()
        self.runner = runner
        self.clock = clock
        self.on_event = on_event
        # Prompt versionado en `prompts/bsaa_agent/v<N>.yaml` (cargado fuera del código).
        self.prompt = prompt or load_agent_prompt()
        # Sin checkpointer explícito, usa `InMemorySaver`: el estado vive solo en el proceso.
        self.grafo = self._construir().compile(checkpointer=checkpointer or InMemorySaver())
        self.ejecucion = ""
        self._inicio = 0.0

    def _construir(self) -> StateGraph:
        """Arma el grafo `START -> decidir <-> actuar -> END`."""
        grafo = StateGraph(EstadoAgente)
        grafo.add_node("decidir", self._decidir)
        grafo.add_node("actuar", self._actuar)
        grafo.add_edge(START, "decidir")
        # Si `decidir` dejó una acción en `pendiente`, pasa a `actuar`; si no, termina.
        grafo.add_conditional_edges("decidir", self._siguiente, ["actuar", END])
        grafo.add_edge("actuar", "decidir")
        return grafo

    def _emit(self, kind: str, **data: Any) -> None:
        """Emite un evento de trazabilidad en vivo (CLI/observabilidad) sin acoplar I/O."""
        if self.on_event:
            self.on_event(kind, data)

    def _config(self) -> dict:
        """Configuración de LangGraph que vincula la ejecución con su `thread_id`."""
        return {"configurable": {"thread_id": self.ejecucion}}

    def _decidir(self, estado: EstadoAgente) -> dict:
        """Revisa el presupuesto y pide al LLM el siguiente paso estructurado."""
        pasos = estado["pasos"]
        # 1) Guardrail de presupuesto ANTES de llamar al LLM (pasos, tokens, USD, tiempo).
        motivo = self.budget.exhausted_totals(
            len(pasos),
            sum(paso.get("tokens", 0) for paso in pasos),
            sum(paso.get("cost_usd", 0.0) for paso in pasos),
            self.clock() - self._inicio,
        )
        if motivo:
            self._emit("decision", run_id=estado["run_id"], motivo=motivo, sin_paso=True)
            return {"motivo": motivo}

        # 2) Renderiza el prompt con herramientas disponibles, pregunta y traza acumulada.
        n = len(pasos) + 1
        mensajes = self.prompt.render(
            tools=describe_tools(self.tools),
            pregunta=estado["pregunta"],
            traza=format_trace([dict_a_paso(paso) for paso in pasos]),
            historial=estado.get("historial", ""),
        )
        # Metadatos que `CallLogger` escribe en `logs/llm_calls.jsonl` (sin texto sensible).
        log_extra = {
            "prompt_name": self.prompt.name,
            "prompt_version": self.prompt.version,
            "agent_kind": "langgraph",
            "agent_run_id": estado["run_id"],
            "agent_step": n,
            "thread_id": estado["thread_id"],
        }
        # 3) Llama al LLM exigiendo `AgentStep` válido (con reparación automática si falla JSON).
        with self.client.track() as uso:
            paso = generate_structured(
                self.client,
                mensajes,
                AgentStep,
                log_extra=log_extra,
                **self.prompt.model_params,
            )
        self._emit(
            "decision",
            run_id=estado["run_id"],
            n=n,
            pensamiento=paso.pensamiento,
            accion=paso.accion,
            herramienta=paso.herramienta,
            argumentos_json=paso.argumentos_json,
            respuesta=paso.respuesta,
        )
        # 4a) Si decidió responder, cierra el ciclo sin pasar por `actuar`.
        if paso.accion == "responder":
            return {"respuesta": paso.respuesta, "motivo": "respuesta"}
        # 4b) Si pidió herramienta, guarda `pendiente` para que LangGraph haga checkpoint
        # antes de ejecutarla en el nodo `actuar`.
        pendiente = {
            "paso": paso.model_dump(),
            "tokens": uso.tokens,
            "cost_usd": uso.cost_usd,
            "latency_ms": uso.latency_ms,
        }
        return {"pendiente": pendiente}

    def _actuar(self, estado: EstadoAgente) -> dict:
        """Ejecuta la herramienta que eligió `decidir` y agrega el paso a la traza."""
        pendiente = estado.get("pendiente")
        if not pendiente:
            return {"motivo": "error"}
        n = len(estado["pasos"]) + 1
        call = AgentStep.model_validate(pendiente["paso"]).as_tool_call(f"paso-{n}")
        self._emit(
            "herramienta",
            run_id=estado["run_id"],
            n=n,
            herramienta=call.name,
            argumentos_json=call.arguments,
        )
        # `ToolRunner` aplica permisos, límite de llamadas, validación Pydantic, timeout,
        # reintentos y registra el evento en `logs/tool_calls.jsonl` con `run_id` y `agent_step`.
        if self.runner is not None:
            self.runner.request_id = estado["run_id"]
            message = self.runner.execute(
                call, run_id=estado["run_id"], agent_step=n
            )
        else:
            message = execute_tool(call, self.tools_by_name)
        try:
            observacion = json.loads(message["content"])
        except (KeyError, json.JSONDecodeError):
            observacion = {"error": {"tipo": "permanente", "mensaje": "Respuesta inválida"}}
        self._emit(
            "observacion",
            run_id=estado["run_id"],
            n=n,
            observacion=observacion,
        )
        # Limpia `pendiente` y agrega el paso completo al historial (`operator.add`).
        return {"pasos": [{**pendiente, "observacion": observacion}], "pendiente": None}

    def _siguiente(self, estado: EstadoAgente) -> str:
        """Arista condicional: si hay acción pendiente va a `actuar`; si no, termina."""
        if estado.get("pendiente"):
            return "actuar"
        return END

    def run(
        self,
        pregunta: str,
        historial: str = "",
        *,
        ejecucion: str | None = None,
        thread_id: str | None = None,
    ) -> AgentResult:
        """Ejecuta un turno nuevo. `ejecucion` es el thread_id del checkpointer."""
        self.ejecucion = ejecucion or thread_id or uuid.uuid4().hex[:8]
        if self.grafo.get_state(self._config()).values:
            raise ValueError(
                f"ya existe la ejecución {self.ejecucion}; usa reanudar o elige otro id."
            )
        entrada: EstadoAgente = {
            "pregunta": pregunta,
            "historial": historial,
            "run_id": self.ejecucion,
            "thread_id": self.ejecucion,
            "pasos": [],
            "pendiente": None,
            "respuesta": None,
            "motivo": None,
        }
        self._emit(
            "inicio",
            run_id=self.ejecucion,
            thread_id=self.ejecucion,
            pregunta=pregunta,
        )
        return self._invocar(entrada)

    def reanudar(self, ejecucion: str) -> AgentResult:
        """Sigue desde el último checkpoint con `invoke(None, config)`."""
        self.ejecucion = ejecucion
        foto = self.grafo.get_state(self._config())
        if not foto.values:
            raise LookupError(f"no hay una ejecución {ejecucion} en el checkpointer.")
        if not foto.next:
            raise ValueError(f"la ejecución {ejecucion} ya terminó ({foto.values['motivo']}).")
        self._emit("reanudada", run_id=ejecucion, pasos=len(foto.values["pasos"]))
        return self._invocar(None)

    def _invocar(self, entrada: EstadoAgente | None) -> AgentResult:
        self._inicio = self.clock()
        track = self.client.track() if self.client is not None else nullcontext()
        error: Exception | None = None
        with track as total:
            try:
                self.grafo.invoke(entrada, self._config(), durability="sync")
            except (StructuredOutputError, AllProvidersFailedError) as exc:
                # El último checkpoint queda guardado: reanudar() sigue desde ahí.
                error = exc
        valores = self.grafo.get_state(self._config()).values
        traza = [dict_a_paso(paso) for paso in valores.get("pasos", [])]
        motivo = valores.get("motivo") or ("error" if error else "error")
        fuentes: list[str] = []
        for step in traza:
            for item in (step.observacion or {}).get("resultados", []) or []:
                ref = item.get("ref") if isinstance(item, dict) else None
                if ref and ref not in fuentes:
                    fuentes.append(ref)
        result = AgentResult(
            respuesta=valores.get("respuesta"),
            traza=traza,
            motivo=motivo,
            llamadas=getattr(total, "calls", 0),
            tokens=getattr(total, "tokens", 0),
            cost_usd=getattr(total, "cost_usd", 0.0),
            latency_ms=getattr(total, "latency_ms", 0.0),
            run_id=valores.get("run_id", self.ejecucion),
            fuentes=fuentes,
        )
        if error is not None:
            self._emit(
                "error",
                run_id=result.run_id,
                error=type(error).__name__,
                detail=str(error),
            )
        # Anota en la última llamada al LLM el motivo de parada y si el RAG encontró citas.
        if getattr(total, "calls", 0) and self.client is not None:
            if self.client.last_request_id:
                self.client.logger.annotate(
                    self.client.last_request_id,
                    stop_reason=result.motivo,
                    rag_encontrado=bool(fuentes),
                )
        self._emit("fin", run_id=result.run_id, resultado=result)
        return result


def dibujar() -> str:
    """El grafo en Mermaid, sin llamar al LLM (se puede pegar en mermaid.live)."""
    return AgenteGrafo(None, []).grafo.get_graph().draw_mermaid()  # type: ignore[arg-type]
