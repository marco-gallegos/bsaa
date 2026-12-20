"""Respuestas falsas para tests del agente: sin red y con guion de pasos."""

from __future__ import annotations

import json

from bsaa.core.llm_client import LLMResponse


def reply(
    payload: dict,
    *,
    tokens_in: int = 10,
    tokens_out: int = 5,
    cost: float = 0.0001,
) -> LLMResponse:
    return LLMResponse(
        text=json.dumps(payload, ensure_ascii=False),
        provider="gemini",
        model="fake-model",
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        latency_ms=12.0,
        cost_usd=cost,
    )


def use_tool(name: str = "consultar_protocolo", **args) -> dict:
    return {
        "pensamiento": f"Necesito {name}.",
        "accion": "usar_herramienta",
        "herramienta": name,
        "argumentos_json": json.dumps(args or {"consulta": "insolación"}),
        "respuesta": None,
    }


def answer(text: str = "Listo.") -> dict:
    return {
        "pensamiento": "Ya tengo lo necesario.",
        "accion": "responder",
        "herramienta": None,
        "argumentos_json": None,
        "respuesta": text,
    }


class FakeProvider:
    """Proveedor guionado: devuelve respuestas o lanza la excepción indicada."""

    name = "gemini"
    model = "fake-model"

    def __init__(self, script: list) -> None:
        self.script = list(script)
        self.calls: list[dict] = []

    def generate(self, messages: list[dict], **params) -> LLMResponse:
        self.calls.append({"messages": messages, "params": params})
        if not self.script:
            raise AssertionError("El guion de FakeProvider se quedó sin respuestas.")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item
