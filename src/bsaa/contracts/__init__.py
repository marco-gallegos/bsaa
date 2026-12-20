"""Contratos Pydantic compartidos entre el CLI, el API y el agente."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field


class TurnRequest(BaseModel):
    message: str = Field(min_length=1, description="Mensaje de la docente.")
    thread_id: str | None = Field(
        default=None, min_length=1, description="Hilo lógico; si falta se crea uno nuevo."
    )


class PendingAction(BaseModel):
    thread_id: str
    user_id: str
    tool_name: str
    arguments: dict[str, object]
    summary: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class TurnResponse(BaseModel):
    thread_id: str
    user_id: str
    status: Literal["completed", "pending_approval", "rejected"]
    answer: str
    stop_reason: str | None = None
    pending_action: PendingAction | None = None
    # Trazabilidad del turno: run_id y pasos del agente (vacíos para el mock).
    run_id: str | None = None
    trace: list[dict] | None = None


class ApprovalRequest(BaseModel):
    approved: bool
    reason: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str = "bsaa"
    agent_mode: str
