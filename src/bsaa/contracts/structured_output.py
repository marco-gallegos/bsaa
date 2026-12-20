"""Salida estructurada: pedir JSON, validarlo con Pydantic y reparar si no cumple.

Copia adaptada del repo de referencia. El agente ReAct devuelve un `AgentStep` por
llamada; si el modelo responde texto inválido, se le devuelve el error de validación y
se reintenta hasta `max_repairs` veces. El proveedor Gemini usa `application/json`,
pero el schema completo va en el system para que el modelo sepa la forma exacta.
"""

from __future__ import annotations

import copy
import json
import re
from typing import TYPE_CHECKING, TypeVar

from pydantic import BaseModel, ValidationError

if TYPE_CHECKING:
    from bsaa.core.llm_client import LLMClient

T = TypeVar("T", bound=BaseModel)

UNSUPPORTED_KEYWORDS = frozenset({"maxLength", "minLength", "pattern", "title", "default"})
_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


class StructuredOutputError(RuntimeError):
    """El modelo no produjo una salida válida después de todas las reparaciones."""

    def __init__(self, schema_name: str, attempts: int, last_error: str) -> None:
        super().__init__(
            f"No se obtuvo un {schema_name} válido después de {attempts} intento(s). "
            f"Último error: {last_error}"
        )
        self.attempts = attempts
        self.last_error = last_error


def sanitize_schema(schema: dict, *, strict: bool = True) -> dict:
    """Copia el JSON Schema quitando palabras que los proveedores no aceptan."""
    schema = copy.deepcopy(schema)
    defs = schema.pop("$defs", {})

    def clean(node):
        if isinstance(node, list):
            return [clean(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            name = node["$ref"].rsplit("/", 1)[-1]
            return clean(copy.deepcopy(defs[name]))
        result = {
            key: clean(value)
            for key, value in node.items()
            if key not in UNSUPPORTED_KEYWORDS
        }
        if "properties" in node:
            result["properties"] = {key: clean(value) for key, value in node["properties"].items()}
            if strict:
                result["required"] = list(node["properties"])
                result["additionalProperties"] = False
        return result

    return clean(schema)


def schema_instruction(schema: dict) -> str:
    return (
        "Responde solo con un objeto JSON válido que cumpla este JSON Schema, sin texto "
        "adicional ni bloques de código:\n" + json.dumps(schema, ensure_ascii=False)
    )


def repair_message(error: ValidationError) -> str:
    """Convierte errores de Pydantic en un mensaje que el modelo pueda corregir."""
    lines = []
    for err in error.errors():
        where = ".".join(str(part) for part in err["loc"]) or "respuesta"
        message = err["msg"].removeprefix("Value error, ")
        lines.append(f"- {where}: {message}")
    return (
        "Tu respuesta anterior no cumple el formato pedido. Errores:\n"
        + "\n".join(lines)
        + "\nResponde de nuevo solo con el JSON corregido."
    )


def _with_instruction(messages: list[dict], instruction: str) -> list[dict]:
    messages = [dict(message) for message in messages]
    if messages and messages[0]["role"] == "system":
        messages[0]["content"] = f"{messages[0]['content']}\n\n{instruction}"
    else:
        messages.insert(0, {"role": "system", "content": instruction})
    return messages


def _strip_fences(text: str) -> str:
    text = text.strip()
    match = _FENCE.match(text)
    return match.group(1) if match else text


def generate_structured[T: BaseModel](
    client: LLMClient,
    messages: list[dict],
    schema: type[T],
    max_repairs: int = 2,
    *,
    log_extra: dict | None = None,
    validation_context: dict | None = None,
    **params,
) -> T:
    """Pide un `schema`, lo valida y repara hasta `max_repairs` veces."""
    sent_schema = sanitize_schema(schema.model_json_schema())
    history = _with_instruction(
        [dict(message) for message in messages], schema_instruction(sent_schema)
    )
    response_format = {"type": "json_object"}

    last_error = ""
    for attempt in range(max_repairs + 1):
        extra = {**(log_extra or {}), "structured_schema": schema.__name__}
        extra["repair_attempt"] = attempt
        response = client.generate(
            history, log_extra=extra, response_format=response_format, **params
        )
        try:
            return schema.model_validate_json(
                _strip_fences(response.text), context=validation_context
            )
        except ValidationError as error:
            last_error = repair_message(error)
            history.append({"role": "assistant", "content": response.text})
            history.append({"role": "user", "content": last_error})

    raise StructuredOutputError(schema.__name__, max_repairs + 1, last_error)
