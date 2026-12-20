"""Cliente LLM con reintentos, backoff exponencial y fallback entre proveedores.

El agente no habla directo con Gemini: pide mensajes al `LLMClient`, que decide el
proveedor, reintenta fallas transitorias, registra cada intento en JSONL y acumula uso
en `track()`. Así los tests pueden inyectar un proveedor falso sin tocar la red.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from bsaa.core.errors import (
    AllProvidersFailedError,
    ProviderError,
    TransientProviderError,
)
from bsaa.core.usage import UsageMeter

if TYPE_CHECKING:
    from bsaa.config import Settings
    from bsaa.core.logger import CallLogger


@dataclass(frozen=True)
class ToolCall:
    """Una herramienta que pidió el modelo; `arguments` es JSON en texto."""

    id: str
    name: str
    arguments: str


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    tokens_in: int
    tokens_out: int
    latency_ms: float
    cost_usd: float
    finish_reason: str | None = None


class LLMClient:
    def __init__(
        self,
        providers: list,
        logger: CallLogger,
        max_retries: int = 3,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not providers:
            raise ValueError("LLMClient necesita al menos un proveedor.")
        self.providers = providers
        self.logger = logger
        self.max_retries = max_retries
        self._sleep = sleep
        self._meters: list[UsageMeter] = []
        self.last_request_id: str | None = None

    @contextmanager
    def track(self) -> Iterator[UsageMeter]:
        """Mide todas las llamadas exitosas dentro del bloque (se puede anidar)."""
        meter = UsageMeter()
        self._meters.append(meter)
        try:
            yield meter
        finally:
            self._meters.remove(meter)

    @classmethod
    def from_settings(cls, settings: Settings) -> LLMClient:
        """Arma la cadena de proveedores a partir de la configuración."""
        from bsaa.core.logger import CallLogger
        from bsaa.core.providers import build_provider

        providers = [build_provider("gemini", settings)]
        return cls(providers, CallLogger(settings.llm_log_path), settings.llm_max_retries)

    def generate(
        self,
        messages: list[dict],
        *,
        log_extra: dict | None = None,
        response_format: dict | None = None,
        **params,
    ) -> LLMResponse:
        """Pide una respuesta recorriendo los proveedores en orden.

        `log_extra` se agrega a cada evento (intento exitoso o fallido) de esta llamada.
        `response_format` es una señal compatible con la API de OpenAI; el proveedor
        Gemini la traduce a `response_mime_type="application/json"` cuando corresponde.
        """
        prompt_chars = sum(len(str(message.get("content") or "")) for message in messages)
        extra = log_extra or {}
        optional = {"response_format": response_format}
        params.update({key: value for key, value in optional.items() if value is not None})
        errors: list[ProviderError] = []

        for index, provider in enumerate(self.providers):
            is_fallback = index > 0
            for attempt in range(self.max_retries + 1):
                start = time.perf_counter()
                try:
                    response = provider.generate(messages, **params)
                except ProviderError as error:
                    self._log_failure(provider, error, start, is_fallback, prompt_chars, extra)
                    if isinstance(error, TransientProviderError) and attempt < self.max_retries:
                        self._sleep(2**attempt + random.uniform(0, 0.25))
                        continue
                    errors.append(error)
                    break
                event = self.logger.log(
                    provider=response.provider,
                    model=response.model,
                    tokens_in=response.tokens_in,
                    tokens_out=response.tokens_out,
                    latency_ms=response.latency_ms,
                    cost_usd=response.cost_usd,
                    fallback=is_fallback,
                    success=True,
                    error_type=None,
                    prompt_chars=prompt_chars,
                    ttft_ms=None,
                    **extra,
                )
                self.last_request_id = event["request_id"]
                for meter in self._meters:
                    meter.add(response)
                return response

        raise AllProvidersFailedError(errors)

    def _log_failure(
        self,
        provider,
        error: ProviderError,
        start: float,
        is_fallback: bool,
        prompt_chars: int,
        extra: dict,
    ) -> None:
        event = self.logger.log(
            provider=provider.name,
            model=getattr(provider, "model", None),
            tokens_in=0,
            tokens_out=0,
            latency_ms=(time.perf_counter() - start) * 1000,
            cost_usd=0.0,
            fallback=is_fallback,
            success=False,
            error_type=type(error).__name__,
            prompt_chars=prompt_chars,
            ttft_ms=None,
            **extra,
        )
        self.last_request_id = event["request_id"]
