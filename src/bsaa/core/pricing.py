"""Cálculo de costo por llamada a partir de tokens de entrada y salida.

Los precios son de lista y sirven para comparar configuraciones; no sustituyen la
factura real del proveedor. Si un modelo no está en la tabla se registra costo 0.0 y
se avisa una sola vez, para no romper el agente por un modelo nuevo.
"""

from __future__ import annotations

import warnings

# Precios ilustrativos en USD por 1M de tokens: (entrada, salida).
PRICES_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-3.5-flash-lite": (0.30, 2.50),
}

_warned_models: set[str] = set()


def cost_usd(model: str, tokens_in: int, tokens_out: int, provider: str | None = None) -> float:
    """Devuelve el costo estimado en USD de una llamada."""
    if provider == "ollama":
        return 0.0
    prices = PRICES_PER_1M.get(model)
    if prices is None:
        if model not in _warned_models:
            _warned_models.add(model)
            warnings.warn(
                f"Modelo sin precio en bsaa/core/pricing.py: {model!r}. Se registra costo 0.0.",
                stacklevel=2,
            )
        return 0.0
    price_in, price_out = prices
    return (tokens_in * price_in + tokens_out * price_out) / 1_000_000
