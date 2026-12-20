"""`consultar_protocolo`: el agente busca en la guía escolar y recibe fragmentos citables.

La herramienta es solo retrieval: embebe la consulta, busca los `k` chunks más cercanos
en ChromaDB y devuelve texto + referencia. El agente es quien decide si ya tiene
suficiente para responder o si busca otra vez con otras palabras.
"""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

from bsaa.contracts.tool_schemas import TOOL_NAME, ConsultarProtocoloArgs, ToolSpec

if TYPE_CHECKING:
    from bsaa.knowledge.store import VectorStore

K = 4  # Fragmentos por búsqueda; el agente puede repetir si no le alcanzan.
TEXTO_MAX = 1_000  # Caracteres por fragmento: la observación completa cabe en el agente.


def _recortar(texto: str) -> str:
    texto = " ".join(texto.split())
    return texto if len(texto) <= TEXTO_MAX else texto[: TEXTO_MAX - 1] + "…"


def etiqueta(metadatos: dict) -> str:
    """Referencia corta y citable de un chunk: `guia-escolar/v1.md#<seccion>`."""
    citation = metadatos.get("citation")
    if citation:
        return str(citation)
    fuente = metadatos.get("fuente", "?")
    seccion = metadatos.get("seccion")
    return f"{fuente}#{seccion}" if seccion else str(fuente)


def consultar_protocolo(
    args: ConsultarProtocoloArgs,
    *,
    store: VectorStore,
    k: int = K,
    umbral: float | None = 0.60,
) -> dict:
    """Busca en el manual y regresa los fragmentos relevantes con su cita."""
    hits = store.search(args.consulta, k=k)
    if umbral is not None:
        hits = [hit for hit in hits if hit.distancia <= umbral]
    if not hits:
        return {
            "resultados": [],
            "nota": (
                "Sin resultados en la guía escolar. Prueba con otras palabras del manual "
                "o responde que no encontraste el protocolo."
            ),
        }
    return {
        "resultados": [
            {
                "ref": etiqueta(hit.metadatos),
                "titulo": hit.metadatos.get("titulo", ""),
                "paginas": hit.metadatos.get("paginas", ""),
                "texto": _recortar(hit.texto),
            }
            for hit in hits
        ]
    }


def consultar_protocolo_tool(
    store: VectorStore,
    *,
    k: int = K,
    umbral: float | None = 0.60,
) -> ToolSpec:
    """La herramienta lista para el agente, ligada a un `VectorStore` ya abierto."""
    return ToolSpec(
        name=TOOL_NAME,
        description=(
            "Busca en la guía escolar de intervención ante emergencias y crisis y regresa "
            "hasta 4 fragmentos relevantes, cada uno con su referencia (`ref`) y su texto. "
            "Úsala para cualquier duda sobre protocolos, primeros auxilios, fenómenos "
            "naturales, violencia o seguridad escolar. Si no encuentras el dato, busca "
            "otra vez con otras palabras del manual. Cita la `ref` de cada dato que uses."
        ),
        args_model=ConsultarProtocoloArgs,
        handler=partial(consultar_protocolo, store=store, k=k, umbral=umbral),
    )
