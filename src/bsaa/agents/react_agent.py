"""Piezas del agente ReAct: decisión estructurada, descripción de herramientas y traza.

Es una adaptación del `agents/react_agent.py` del repo de referencia. En BSAA el ciclo
corre dentro de LangGraph (`grafo_react.py`); aquí quedan el contrato `AgentStep` y las
funciones puras que convierten herramientas/traza en texto para el prompt.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, model_validator

from bsaa.contracts.structured_output import sanitize_schema
from bsaa.prompting import PromptKit

PROMPTS_DIR = Path(__file__).resolve().parents[3] / "prompts"
OBSERVATION_LIMIT = 4_000
TRUNCATION_MARK = "[…recortado]"

# on_event(tipo, datos): "inicio", "decision", "herramienta", "observacion", "error", "fin".
EventHandler = Callable[[str, dict[str, Any]], None]


class AgentStep(BaseModel):
    """Un paso del ciclo ReAct: pensar, decidir herramienta o responder."""

    pensamiento: str
    accion: Literal["usar_herramienta", "responder"]
    herramienta: str | None = None
    argumentos_json: str | None = None
    respuesta: str | None = None

    @model_validator(mode="after")
    def _accion_completa(self) -> AgentStep:
        if self.accion == "usar_herramienta":
            if not self.herramienta:
                raise ValueError(
                    'Con accion "usar_herramienta" debes indicar "herramienta" con su nombre.'
                )
            if self.argumentos_json:
                try:
                    json.loads(self.argumentos_json)
                except json.JSONDecodeError as error:
                    raise ValueError(
                        f'"argumentos_json" debe ser un objeto JSON válido en texto: {error.msg}.'
                    ) from error
        elif not self.respuesta:
            raise ValueError('Con accion "responder" debes escribir la "respuesta" final.')
        return self

    def as_tool_call(self, step_id: str):
        from bsaa.core.llm_client import ToolCall  # evita import circular en runtime

        return ToolCall(step_id, self.herramienta or "", self.argumentos_json or "{}")


def describe_tools(tools: list) -> str:
    """Nombre, descripción y schema de argumentos de cada herramienta, para el prompt."""
    if not tools:
        return "(ninguna: responde con lo que ya sabes)"
    lines = []
    for tool in tools:
        schema = sanitize_schema(tool.args_model.model_json_schema(), strict=False)
        lines.append(f"- {tool.name}: {tool.description}")
        lines.append(f"  argumentos_json: {json.dumps(schema, ensure_ascii=False)}")
    return "\n".join(lines)


def format_observation(observacion: dict | None) -> str:
    text = json.dumps(observacion, ensure_ascii=False)
    if len(text) > OBSERVATION_LIMIT:
        text = text[:OBSERVATION_LIMIT] + TRUNCATION_MARK
    return text


def format_trace(traza: list) -> str:
    lines = []
    for n, step in enumerate(traza, start=1):
        paso = step.paso
        lines.append(f"Paso {n} · Pensamiento: {paso.pensamiento}")
        lines.append(f"Paso {n} · Acción: {paso.herramienta} {paso.argumentos_json or '{}'}")
        lines.append(f"Paso {n} · Observación: {format_observation(step.observacion)}")
    return "\n".join(lines)


def load_agent_prompt():
    """Carga la versión activa del prompt del agente."""
    return PromptKit(PROMPTS_DIR).get("bsaa_agent")
