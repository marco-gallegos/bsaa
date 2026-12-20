"""Contratos de herramientas: qué recibe cada una y cómo se describe al modelo.

En este MVP solo existe la herramienta de lectura `consultar_protocolo`, que busca en
ChromaDB. Los contratos de escritura (`registrar_incidente`, `registrar_bitacora`)
llegarán en la siguiente fase con aprobación humana.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

from bsaa.contracts.structured_output import sanitize_schema

ErrorTipo = Literal["validacion", "negocio", "transitorio", "permanente", "permiso", "limite"]


def tool_error(
    tipo: ErrorTipo, mensaje: str, *, reintentable: bool = False, sugerencia: str | None = None
) -> dict:
    """Error de herramienta con forma fija, para que el modelo sepa qué hacer después."""
    return {
        "error": {
            "tipo": tipo,
            "mensaje": mensaje,
            "reintentable": reintentable,
            "sugerencia": sugerencia,
        }
    }


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    args_model: type[BaseModel]
    handler: Callable[..., dict]
    needs_request_id: bool = False

    def to_openai(self) -> dict:
        """Definición de la herramienta para el prompt (formato OpenAI-like)."""
        parameters = sanitize_schema(self.args_model.model_json_schema(), strict=False)
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": parameters,
            },
        }


class ConsultarProtocoloArgs(BaseModel):
    consulta: str = Field(
        min_length=3,
        description=(
            "Qué buscar en la guía escolar, con palabras del manual: situación, síntoma, "
            "nombre del protocolo o tema (por ejemplo «insolación», «alerta sísmica»)"
        ),
    )


# La definición concreta se construye en `bsaa.tools.protocolos` porque necesita el
# `VectorStore` abierto. Este nombre queda reservado para que el agente lo use.
TOOL_NAME = "consultar_protocolo"
