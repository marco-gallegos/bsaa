"""Presupuesto del agente y motivos de parada.

El presupuesto se revisa **antes** de cada paso, nunca después: así un agente no puede
quedar atrapado en un ciclo de herramientas ni gastar más de lo configurado. Cada motivo
de parada queda en la traza y en el log para poder auditar la ejecución.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from bsaa.agents.trace import TraceStep

# "aprobacion" queda reservado para cuando existan herramientas de escritura.
StopReason = Literal[
    "respuesta", "max_pasos", "presupuesto", "sin_progreso", "timeout", "error", "aprobacion"
]


@dataclass(frozen=True)
class AgentBudget:
    """Límites de un recorrido."""

    max_pasos: int = 6
    max_tokens: int = 12_000
    max_usd: float = 0.02
    max_segundos: float = 45

    def exhausted(self, traza: list[TraceStep], elapsed_s: float) -> StopReason | None:
        return self.exhausted_totals(
            len(traza),
            sum(step.tokens for step in traza),
            sum(step.cost_usd for step in traza),
            elapsed_s,
        )

    def exhausted_totals(
        self, pasos: int, tokens: int, cost_usd: float, elapsed_s: float
    ) -> StopReason | None:
        if pasos >= self.max_pasos:
            return "max_pasos"
        if tokens >= self.max_tokens or cost_usd >= self.max_usd:
            return "presupuesto"
        if elapsed_s >= self.max_segundos:
            return "timeout"
        return None
