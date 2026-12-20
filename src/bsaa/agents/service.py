"""Servicio del agente LangGraph, independiente del CLI y del API.

Es el adaptador que implementa el mismo contrato `AgentService` que el mock:

- `run_turn` crea o reutiliza un `thread_id` y ejecuta el grafo ReAct con RAG;
- `resume` retoma desde el último checkpoint de LangGraph;
- `approve`/`list_pending` quedan vacíos porque en este MVP solo existe la herramienta
  de lectura `consultar_protocolo` (las escrituras con aprobación llegan después).

La persistencia de checkpoints es SQLite (`CHECKPOINTS_DB`). Se abre una conexión
por operación para que CLI y API puedan compartir el mismo archivo sin hilos abiertos.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from bsaa.agents.budget import AgentBudget
from bsaa.agents.grafo_react import AgenteGrafo, abrir_checkpointer
from bsaa.agents.tools import ToolRunner
from bsaa.config import Settings
from bsaa.contracts import PendingAction, TurnResponse
from bsaa.knowledge.embeddings import make_embedder
from bsaa.knowledge.store import STORE_PATH, open_store
from bsaa.service import NoPendingApprovalError, ThreadNotFoundError
from bsaa.tools.protocolos import consultar_protocolo_tool


class LangGraphAgentService:
    def __init__(
        self,
        settings: Settings,
        *,
        client=None,
        store=None,
        tools=None,
        checkpointer=None,
        runner=None,
        budget: AgentBudget | None = None,
        on_event=None,
    ) -> None:
        self.settings = settings
        self._client = client
        self._store = store
        self._tools = tools
        self._checkpointer = checkpointer
        self._runner = runner
        self._budget = budget or AgentBudget()
        self._on_event = on_event

    def _get_client(self):
        if self._client is None:
            from bsaa.core.llm_client import LLMClient

            self._client = LLMClient.from_settings(self.settings)
        return self._client

    def _get_store(self):
        if self._store is None:
            self._store = open_store(make_embedder("gemini"), path=STORE_PATH)
        return self._store

    def _get_tools(self) -> list:
        if self._tools is None:
            self._tools = [
                consultar_protocolo_tool(
                    self._get_store(),
                    k=self.settings.rag_k,
                    umbral=self.settings.rag_umbral,
                )
            ]
        return self._tools

    def _build_graph(self, saver) -> AgenteGrafo:
        tools = self._get_tools()
        runner = self._runner or ToolRunner(
            tools,
            rol="lectura",
            log_path=self.settings.tool_log_path,
        )
        return AgenteGrafo(
            self._get_client(),
            tools,
            budget=self._budget,
            runner=runner,
            checkpointer=saver,
            on_event=self._on_event,
        )

    @contextmanager
    def _graph(self) -> Iterator[AgenteGrafo]:
        if self._checkpointer is not None:
            yield self._build_graph(self._checkpointer)
            return
        with abrir_checkpointer(Path(self.settings.checkpoints_db)) as saver:
            yield self._build_graph(saver)

    def run_turn(
        self, user_id: str, message: str, thread_id: str | None = None
    ) -> TurnResponse:
        thread_id = thread_id or f"t-{uuid4().hex[:8]}"
        with self._graph() as graph:
            result = graph.run(message, ejecucion=thread_id)
        return TurnResponse(
            thread_id=thread_id,
            user_id=user_id,
            status="completed",
            answer=result.respuesta or "",
            stop_reason=result.motivo,
            run_id=result.run_id,
            trace=result.to_dict()["pasos"],
        )

    def resume(self, user_id: str, thread_id: str) -> TurnResponse:
        with self._graph() as graph:
            try:
                result = graph.reanudar(thread_id)
            except LookupError as error:
                raise ThreadNotFoundError(f"No existe el hilo {thread_id}.") from error
            except ValueError as error:
                raise ThreadNotFoundError(
                    f"No se puede retomar el hilo {thread_id}: {error}"
                ) from error
        return TurnResponse(
            thread_id=thread_id,
            user_id=user_id,
            status="completed",
            answer=result.respuesta or "",
            stop_reason=result.motivo,
            run_id=result.run_id,
            trace=result.to_dict()["pasos"],
        )

    def approve(self, user_id: str, thread_id: str, *, approved: bool) -> TurnResponse:
        raise NoPendingApprovalError(
            f"El hilo {thread_id} no tiene una escritura pendiente de aprobación."
        )

    def list_pending(self, user_id: str) -> list[PendingAction]:
        return []
