"""Capa de servicio independiente de la interfaz (CLI y API).

Contrato que implementará el agente real en las siguientes fases. Por ahora
solo existe una implementación mock.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import uuid4

from bsaa.contracts import PendingAction, TurnResponse


def create_service(settings, *, on_event=None):
    """Construye el `AgentService` según `AGENT_MODE` (`mock` o `agent`)."""
    if settings.agent_mode == "mock":
        return MockAgentService()
    if settings.agent_mode in ("agent", "langgraph"):
        from bsaa.agents.service import LangGraphAgentService

        return LangGraphAgentService(settings, on_event=on_event)
    raise ValueError(
        f"AGENT_MODE desconocido: {settings.agent_mode!r}. Usa 'mock' o 'agent'."
    )


class ThreadNotFoundError(LookupError):
    """El hilo no existe o pertenece a otro usuario."""


class NoPendingApprovalError(RuntimeError):
    """El hilo no tiene una escritura esperando aprobación."""


@dataclass
class _MockThread:
    user_id: str
    thread_id: str
    last_message: str


class AgentService(Protocol):
    def run_turn(
        self, user_id: str, message: str, thread_id: str | None = None
    ) -> TurnResponse: ...

    def resume(self, user_id: str, thread_id: str) -> TurnResponse: ...

    def approve(self, user_id: str, thread_id: str, *, approved: bool) -> TurnResponse: ...

    def list_pending(self, user_id: str) -> list[PendingAction]: ...


class MockAgentService:
    """Agente mock en memoria para ejercitar CLI, API y contratos.

    No llama a ningún LLM ni escribe registros. Mantiene hilos y aprobaciones
    pendientes en memoria para que los endpoints y comandos tengan un flujo
    completo mientras llega el grafo real.
    """

    def __init__(self) -> None:
        self._threads: dict[str, _MockThread] = {}
        self._pending: dict[str, PendingAction] = {}

    def run_turn(self, user_id: str, message: str, thread_id: str | None = None) -> TurnResponse:
        thread_id = thread_id or f"t-{uuid4().hex[:8]}"
        existing = self._threads.get(thread_id)
        if existing is not None and existing.user_id != user_id:
            raise ThreadNotFoundError(f"No existe el hilo {thread_id}.")

        self._threads[thread_id] = _MockThread(
            user_id=user_id, thread_id=thread_id, last_message=message
        )
        return TurnResponse(
            thread_id=thread_id,
            user_id=user_id,
            status="completed",
            answer=f"[mock] Recibí tu mensaje: {message}",
            stop_reason="mock",
        )

    def resume(self, user_id: str, thread_id: str) -> TurnResponse:
        thread = self._get_thread(user_id, thread_id)
        return TurnResponse(
            thread_id=thread_id,
            user_id=user_id,
            status="completed",
            answer=f"[mock] Hilo retomado: {thread.last_message}",
            stop_reason="mock",
        )

    def approve(self, user_id: str, thread_id: str, *, approved: bool) -> TurnResponse:
        self._get_thread(user_id, thread_id)
        pending = self._pending.pop(thread_id, None)
        if pending is None:
            raise NoPendingApprovalError(
                f"El hilo {thread_id} no tiene una escritura pendiente de aprobación."
            )
        status = "completed" if approved else "rejected"
        answer = (
            f"[mock] Aprobaste {pending.tool_name} en el hilo {thread_id}."
            if approved
            else f"[mock] Rechazaste {pending.tool_name} en el hilo {thread_id}."
        )
        return TurnResponse(
            thread_id=thread_id,
            user_id=user_id,
            status=status,
            answer=answer,
            stop_reason="mock",
        )

    def list_pending(self, user_id: str) -> list[PendingAction]:
        return [item for item in self._pending.values() if item.user_id == user_id]

    def _get_thread(self, user_id: str, thread_id: str) -> _MockThread:
        thread = self._threads.get(thread_id)
        if thread is None or thread.user_id != user_id:
            raise ThreadNotFoundError(f"No existe el hilo {thread_id}.")
        return thread
