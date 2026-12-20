"""Tests de la herramienta `consultar_protocolo` sobre un store falso."""

from __future__ import annotations

from bsaa.contracts.tool_schemas import ConsultarProtocoloArgs
from bsaa.knowledge.store import Hit
from bsaa.tools.protocolos import consultar_protocolo, consultar_protocolo_tool


class Store:
    def __init__(self, hits):
        self.hits = hits
        self.llamadas = []

    def search(self, consulta: str, k: int = 5, where=None):
        self.llamadas.append((consulta, k))
        return self.hits[:k]


def test_tool_returns_citable_fragments() -> None:
    store = Store(
        [
            Hit(
                "c1",
                "Texto del protocolo de insolación.",
                {
                    "citation": "guia-escolar/v1.md#insolacion-y-golpe-de-calor",
                    "titulo": "Insolación y golpe de calor",
                    "paginas": "171",
                },
                0.2,
            )
        ]
    )
    result = consultar_protocolo(ConsultarProtocoloArgs(consulta="insolación"), store=store)
    assert store.llamadas == [("insolación", 4)]
    assert result["resultados"][0]["ref"] == "guia-escolar/v1.md#insolacion-y-golpe-de-calor"
    assert result["resultados"][0]["texto"] == "Texto del protocolo de insolación."


def test_tool_filters_by_threshold_and_handles_empty() -> None:
    store = Store(
        [
            Hit("lejano", "otro tema", {"citation": "guia-escolar/v1.md#sismos"}, 0.9),
        ]
    )
    result = consultar_protocolo(
        ConsultarProtocoloArgs(consulta="insolación"), store=store, umbral=0.6
    )
    assert result["resultados"] == []
    assert "Sin resultados" in result["nota"]


def test_tool_spec_is_readable_by_agent() -> None:
    spec = consultar_protocolo_tool(Store([]))
    assert spec.name == "consultar_protocolo"
    assert "ref" in spec.description
    schema = spec.to_openai()["function"]["parameters"]
    assert "consulta" in schema["properties"]
