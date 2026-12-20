"""Traza de una ejecución del agente: cada paso con lo que decidió, observó y costó.

`AgentResult` es lo que reciben CLI/API y los tests; `TraceStep` es el detalle por paso.
La traza se guarda también en el estado de LangGraph (checkpoint) y se puede serializar
a JSON para trazabilidad. No se debe confundir con el log JSONL: la traza contiene el
texto de la decisión/observación para depurar; el log persistente guarda solo metadatos.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bsaa.agents.budget import StopReason
    from bsaa.agents.react_agent import AgentStep


@dataclass(frozen=True)
class TraceStep:
    paso: AgentStep
    observacion: dict | None
    tokens: int
    cost_usd: float
    latency_ms: float


@dataclass(frozen=True)
class AgentResult:
    respuesta: str | None
    traza: list[TraceStep]
    motivo: StopReason
    llamadas: int
    tokens: int
    cost_usd: float
    latency_ms: float
    run_id: str = ""
    fuentes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Representación serializable para `TurnResponse.trace` y pruebas."""
        return {
            "run_id": self.run_id,
            "respuesta": self.respuesta,
            "motivo": self.motivo,
            "llamadas": self.llamadas,
            "tokens": self.tokens,
            "cost_usd": self.cost_usd,
            "latency_ms": self.latency_ms,
            "fuentes": self.fuentes,
            "pasos": [
                {
                    "pensamiento": step.paso.pensamiento,
                    "accion": step.paso.accion,
                    "herramienta": step.paso.herramienta,
                    "argumentos_json": step.paso.argumentos_json,
                    "respuesta": step.paso.respuesta,
                    "observacion": step.observacion,
                    "tokens": step.tokens,
                    "cost_usd": step.cost_usd,
                    "latency_ms": step.latency_ms,
                }
                for step in self.traza
            ],
        }
