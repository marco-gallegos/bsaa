"""Medición de uso: llamadas, tokens, costo y latencia de un bloque de código.

`LLMClient.track()` abre un `UsageMeter`; cada respuesta exitosa suma sus contadores.
Los intentos fallidos no se suman porque no consumieron tokens facturables (o el
proveedor no reportó uso). Es la base de la trazabilidad de costo y latencia.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bsaa.core.llm_client import LLMResponse


@dataclass(eq=False)
class UsageMeter:
    """Acumula el uso de las respuestas exitosas dentro de un bloque `track()`."""

    calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0

    @property
    def tokens(self) -> int:
        return self.tokens_in + self.tokens_out

    def add(self, response: LLMResponse) -> None:
        self.calls += 1
        self.tokens_in += response.tokens_in
        self.tokens_out += response.tokens_out
        self.cost_usd += response.cost_usd
        self.latency_ms += response.latency_ms
