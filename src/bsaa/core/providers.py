"""Proveedor Gemini para el agente (SDK oficial `google-genai`).

Usamos la API nativa de Gemini en vez de un endpoint compatible con OpenAI porque el
proyecto ya depende de `google-genai` para los embeddings. El proveedor solo traduce
mensajes y errores; los reintentos, el log y el costo viven en `LLMClient`.
"""

from __future__ import annotations

import os
import time
from typing import TYPE_CHECKING, Protocol

from bsaa.core import pricing
from bsaa.core.errors import PermanentProviderError, TransientProviderError
from bsaa.core.llm_client import LLMResponse

if TYPE_CHECKING:
    from bsaa.config import Settings

TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}


class Provider(Protocol):
    name: str
    model: str

    def generate(self, messages: list[dict], **params) -> LLMResponse: ...


def _content_from_message(message: dict) -> dict:
    role = message.get("role", "user")
    return {
        "role": "model" if role == "assistant" else "user",
        "parts": [{"text": str(message.get("content") or "")}],
    }


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        timeout_s: float = 30,
        *,
        client=None,
    ) -> None:
        self.model = model
        self._api_key = api_key
        self.timeout_s = timeout_s
        self._client = client

    def _get_client(self):
        if self._client is not None:
            return self._client
        from google import genai

        if not self._api_key:
            raise PermanentProviderError(
                self.name,
                "Falta GEMINI_API_KEY para el agente.",
            )
        self._client = genai.Client(api_key=self._api_key)
        return self._client

    def generate(self, messages: list[dict], **params) -> LLMResponse:
        from google.genai import errors, types

        system_parts = [
            str(message.get("content") or "")
            for message in messages
            if message.get("role") == "system"
        ]
        contents = [
            _content_from_message(message)
            for message in messages
            if message.get("role") != "system"
        ]
        response_format = params.pop("response_format", None)
        temperature = params.pop("temperature", None)
        config_kwargs: dict = {}
        if system_parts:
            config_kwargs["system_instruction"] = "\n\n".join(system_parts)
        if temperature is not None:
            config_kwargs["temperature"] = temperature
        if response_format is not None:
            config_kwargs["response_mime_type"] = "application/json"
        # Cualquier otro parámetro (por ejemplo max_output_tokens) se pasa tal cual.
        config_kwargs.update({key: value for key, value in params.items() if value is not None})

        start = time.perf_counter()
        try:
            response = self._get_client().models.generate_content(
                model=self.model,
                contents=contents,
                config=types.GenerateContentConfig(**config_kwargs),
            )
        except errors.APIError as error:
            status_code = getattr(error, "code", None)
            if status_code in TRANSIENT_STATUS_CODES:
                raise TransientProviderError(self.name, str(error), status_code) from error
            raise PermanentProviderError(self.name, str(error), status_code) from error
        except Exception as error:  # timeout/red del SDK
            name = type(error).__name__
            if "timeout" in name.lower() or "connection" in name.lower():
                raise TransientProviderError(self.name, str(error)) from error
            raise PermanentProviderError(self.name, str(error)) from error
        latency_ms = (time.perf_counter() - start) * 1000

        text = getattr(response, "text", None) or ""
        usage = getattr(response, "usage_metadata", None)
        tokens_in = int(getattr(usage, "prompt_token_count", 0) or 0)
        tokens_out = int(getattr(usage, "candidates_token_count", 0) or 0)
        return LLMResponse(
            text=text,
            provider=self.name,
            model=self.model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            latency_ms=latency_ms,
            cost_usd=pricing.cost_usd(self.model, tokens_in, tokens_out, provider=self.name),
            finish_reason=getattr(response, "finish_reason", None),
        )


def build_provider(name: str, settings: Settings) -> Provider:
    """Crea el proveedor configurado. Por ahora el MVP usa solo Gemini."""
    if name == "gemini":
        api_key = settings.gemini_api_key or os.getenv("GEMINI_API_KEY", "")
        return GeminiProvider(
            settings.gemini_model,
            api_key=api_key or None,
            timeout_s=settings.llm_timeout_s,
        )
    raise ValueError(f"Proveedor desconocido: {name!r}. Usa gemini.")
