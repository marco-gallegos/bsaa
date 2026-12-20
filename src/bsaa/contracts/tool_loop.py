"""Ciclo mínimo de herramientas cuando no se usa `ToolRunner`.

En el grafo siempre se pasa un `ToolRunner` con política y log; esta función queda como
fallback para pruebas pequeñas y para reutilizar la validación Pydantic de argumentos.
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING

from pydantic import ValidationError

if TYPE_CHECKING:
    from bsaa.contracts.tool_schemas import ToolSpec
    from bsaa.core.llm_client import ToolCall

logger = logging.getLogger(__name__)


def _invalid_args(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(part) for part in err['loc'])}: {err['msg']}"
        if err["loc"]
        else err["msg"]
        for err in error.errors()
    )


def execute_tool(call: ToolCall, tools: dict[str, ToolSpec]) -> dict:
    """Ejecuta una herramienta y regresa el mensaje `tool`; nunca lanza."""

    def tool_message(payload: dict) -> dict:
        return {
            "role": "tool",
            "tool_call_id": call.id,
            "content": json.dumps(payload, ensure_ascii=False),
        }

    spec = tools.get(call.name)
    if spec is None:
        return tool_message({"error": f"La herramienta {call.name} no existe"})
    try:
        args = spec.args_model.model_validate_json(call.arguments or "{}")
    except ValidationError as error:
        return tool_message({"error": f"Argumentos inválidos: {_invalid_args(error)}"})
    try:
        return tool_message(spec.handler(args))
    except Exception:
        logger.warning("La herramienta %s falló", call.name, exc_info=True)
        return tool_message({"error": f"La herramienta {call.name} falló"})
