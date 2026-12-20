"""Errores del cliente LLM y de la salida estructurada.

Se separan los errores transitorios (red, cuota temporal) de los permanentes (llave
inválida, modelo inexistente) porque el `LLMClient` reintenta los primeros y pasa al
siguiente proveedor con los segundos.
"""

from __future__ import annotations


class ProviderError(RuntimeError):
    """Error de un proveedor de LLM."""

    def __init__(self, provider: str, message: str, status_code: int | None = None) -> None:
        super().__init__(f"{provider}: {message}")
        self.provider = provider
        self.status_code = status_code


class TransientProviderError(ProviderError):
    """Falla pasajera: tiene sentido reintentar la misma llamada."""


class PermanentProviderError(ProviderError):
    """Falla que no se arregla reintentando; toca otro proveedor o abortar."""


class AllProvidersFailedError(RuntimeError):
    """Todos los proveedores de la cadena fallaron."""

    def __init__(self, errors: list[ProviderError]) -> None:
        detail = "; ".join(str(error) for error in errors) or "sin proveedores"
        super().__init__(f"Todos los proveedores fallaron: {detail}")
        self.errors = errors
