"""Tests del agente ReAct en LangGraph: RAG como herramienta, traza y checkpoints."""

from __future__ import annotations

import json
from dataclasses import dataclass

from langgraph.checkpoint.memory import InMemorySaver

from bsaa.agents.budget import AgentBudget
from bsaa.agents.grafo_react import AgenteGrafo, dict_a_paso
from bsaa.agents.tools import ToolRunner
from bsaa.contracts.tool_schemas import ConsultarProtocoloArgs, ToolSpec
from bsaa.core.errors import PermanentProviderError
from bsaa.core.llm_client import LLMClient
from bsaa.core.logger import CallLogger
from bsaa.knowledge.store import Hit
from tests.agent_helpers import FakeProvider, answer, reply, use_tool


@dataclass
class FakeStore:
    hits: list[Hit]

    def search(self, pregunta: str, k: int = 5, where=None) -> list[Hit]:
        return self.hits[:k]

    def count(self) -> int:
        return len(self.hits)


def make_store() -> FakeStore:
    return FakeStore(
        [
            Hit(
                "guia#0",
                "Llevar al alumno a la sombra, llamar al 911 y dar líquidos frescos.",
                {
                    "citation": "guia-escolar/v1.md#insolacion-y-golpe-de-calor",
                    "titulo": "Insolación y golpe de calor",
                    "paginas": "171",
                },
                0.20,
            )
        ]
    )


def make_tool(store: FakeStore) -> ToolSpec:
    def handler(args: ConsultarProtocoloArgs) -> dict:
        return {
            "resultados": [
                {
                    "ref": "guia-escolar/v1.md#insolacion-y-golpe-de-calor",
                    "titulo": "Insolación y golpe de calor",
                    "paginas": "171",
                    "texto": "Llevar al alumno a la sombra.",
                }
            ]
        }

    return ToolSpec(
        name="consultar_protocolo",
        description="Busca protocolos.",
        args_model=ConsultarProtocoloArgs,
        handler=handler,
    )


def make_agent(tmp_path, script, **kwargs):
    provider = FakeProvider([reply(p) if isinstance(p, dict) else p for p in script])
    client = LLMClient([provider], CallLogger(tmp_path / "llm.jsonl"))
    store = make_store()
    tool = make_tool(store)
    runner = ToolRunner([tool], log_path=tmp_path / "tools.jsonl")
    agent = AgenteGrafo(
        client,
        [tool],
        runner=runner,
        checkpointer=kwargs.pop("checkpointer", InMemorySaver()),
        **kwargs,
    )
    return provider, client, agent


def test_agent_calls_rag_tool_and_answers_with_trace(tmp_path) -> None:
    eventos = []
    provider, client, agent = make_agent(
        tmp_path,
        [
            use_tool("consultar_protocolo", consulta="insolación"),
            answer("Lleva al alumno a la sombra y llama al 911."),
        ],
        on_event=lambda kind, data: eventos.append(kind),
    )

    result = agent.run("¿Qué hago ante una insolación?", ejecucion="r1")

    assert result.motivo == "respuesta"
    assert result.respuesta == "Lleva al alumno a la sombra y llama al 911."
    assert result.run_id == "r1"
    assert result.fuentes == ["guia-escolar/v1.md#insolacion-y-golpe-de-calor"]
    assert len(result.traza) == 1
    step = result.traza[0]
    assert step.paso.herramienta == "consultar_protocolo"
    ref = step.observacion["resultados"][0]["ref"]
    assert ref == "guia-escolar/v1.md#insolacion-y-golpe-de-calor"
    assert (result.llamadas, result.tokens) == (2, 30)
    assert eventos == ["inicio", "decision", "herramienta", "observacion", "decision", "fin"]
    assert len(provider.calls) == 2
    # El segundo paso recibe la traza con la observación del primero.
    assert "<traza>" in provider.calls[1]["messages"][-1]["content"]
    assert "Paso 1 · Observación:" in provider.calls[1]["messages"][-1]["content"]

    # Trazabilidad persistente: LLM y herramientas en JSONL.
    llm_events = [json.loads(line) for line in (tmp_path / "llm.jsonl").read_text().splitlines()]
    tool_events = [json.loads(line) for line in (tmp_path / "tools.jsonl").read_text().splitlines()]
    assert len(llm_events) == 2
    assert all(event["agent_run_id"] == "r1" for event in llm_events)
    assert llm_events[0]["prompt_name"] == "bsaa_agent"
    assert tool_events[0]["tool_name"] == "consultar_protocolo"
    assert tool_events[0]["rag_hits"] == 1
    # Los logs no guardan texto de la pregunta ni del prompt.
    assert "insolación" not in (tmp_path / "llm.jsonl").read_text()
    assert "insolación" not in (tmp_path / "tools.jsonl").read_text()


def test_agent_budget_stops_before_extra_llm_call(tmp_path) -> None:
    provider, _, agent = make_agent(
        tmp_path,
        [use_tool("consultar_protocolo", consulta="insolación")],
        budget=AgentBudget(max_pasos=1),
    )

    result = agent.run("¿Qué hago ante una insolación?", ejecucion="r2")

    assert result.motivo == "max_pasos"
    assert result.respuesta is None
    assert len(provider.calls) == 1


def test_agent_state_is_json_and_survives_checkpoint(tmp_path) -> None:
    saver = InMemorySaver()
    _, _, agent = make_agent(
        tmp_path,
        [use_tool("consultar_protocolo", consulta="insolación"), answer("Listo.")],
        checkpointer=saver,
    )
    agent.run("¿Qué hago ante una insolación?", ejecucion="r3")

    state = agent.grafo.get_state({"configurable": {"thread_id": "r3"}}).values
    assert json.loads(json.dumps(state)) == state
    assert state["pasos"][0]["paso"]["herramienta"] == "consultar_protocolo"
    assert dict_a_paso(state["pasos"][0]).paso.accion == "usar_herramienta"


def test_agent_resumes_from_checkpoint_without_repeating_tool(tmp_path) -> None:
    saver = InMemorySaver()
    caida = PermanentProviderError("gemini", "sin cuota")
    _, _, agent = make_agent(
        tmp_path,
        [use_tool("consultar_protocolo", consulta="insolación"), caida],
        checkpointer=saver,
    )
    first = agent.run("¿Qué hago ante una insolación?", ejecucion="r4")
    assert first.motivo == "error"
    assert len(first.traza) == 1

    provider, _, resumed = make_agent(
        tmp_path,
        [answer("Respuesta retomada.")],
        checkpointer=saver,
    )
    second = resumed.reanudar("r4")
    assert second.motivo == "respuesta"
    assert second.respuesta == "Respuesta retomada."
    assert len(second.traza) == 1
    assert len(provider.calls) == 1
    assert provider.calls[0]["messages"][-1]["content"].count("Paso 1 · Observación:") == 1


def test_agent_rejects_duplicate_execution_id(tmp_path) -> None:
    _, _, agent = make_agent(tmp_path, [answer("Hola.")])
    agent.run("Hola", ejecucion="r5")
    try:
        agent.run("Otra", ejecucion="r5")
    except ValueError as error:
        assert "ya existe la ejecución r5" in str(error)
    else:
        raise AssertionError("Debió rechazar el id repetido")
