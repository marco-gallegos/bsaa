from __future__ import annotations

import pytest

from bsaa.knowledge.chunking import (
    chunk_document,
    chunk_file,
    estimate_tokens,
    split_recursivo,
)
from bsaa.knowledge.ingest import Document


def make_doc(texto: str, *, seccion: str = "sismos", titulo: str = "Sismos") -> Document:
    return Document(
        doc_id="guia.pdf",
        texto=texto,
        metadatos={
            "fuente": "guia.pdf",
            "tipo_doc": "guia_escolar",
            "titulo": titulo,
            "seccion": seccion,
            "capitulo": "5. Fenómenos perturbadores",
            "paginas": "86",
            "pagina_inicio": 86,
            "pagina_fin": 86,
            "citation": f"guia-escolar/v1.md#{seccion}",
            "hash": "abc",
        },
    )


def test_split_recursivo_keeps_short_text_and_respects_budget() -> None:
    assert split_recursivo("Texto corto.", 100) == ["Texto corto."]

    long_text = "\n\n".join(f"Párrafo {n} " + ("palabra " * 30) for n in range(6))
    pieces = split_recursivo(long_text, 80)

    assert len(pieces) > 1
    assert all(estimate_tokens(piece) <= 80 for piece in pieces)
    assert all(piece.strip() for piece in pieces)


def test_chunk_document_preserves_section_metadata() -> None:
    doc = make_doc("Primer párrafo.\n\n" + "palabra " * 300)
    chunks = chunk_document(doc, max_tokens=100)

    assert len(chunks) > 1
    assert all(chunk.metadatos["seccion"] == "sismos" for chunk in chunks)
    assert all(chunk.metadatos["citation"] == "guia-escolar/v1.md#sismos" for chunk in chunks)
    assert all(chunk.metadatos["doc_id"] == "guia.pdf" for chunk in chunks)
    assert all(chunk.metadatos["paginas"] == "86" for chunk in chunks)


def test_chunk_file_renumbers_continuously_across_sections() -> None:
    docs = [
        make_doc("Alerta sísmica. No correr.", seccion="sismos", titulo="Sismos"),
        make_doc("Dar suero oral.", seccion="deshidratacion", titulo="Deshidratación"),
    ]
    chunks = chunk_file(docs, max_tokens=50)

    assert [chunk.metadatos["n"] for chunk in chunks] == list(range(len(chunks)))
    assert [chunk.chunk_id for chunk in chunks] == [
        f"guia.pdf#{n}" for n in range(len(chunks))
    ]
    assert [chunk.metadatos["seccion"] for chunk in chunks] == ["sismos", "deshidratacion"]


def test_chunk_document_rejects_non_positive_budget() -> None:
    with pytest.raises(ValueError):
        chunk_document(make_doc("texto"), max_tokens=0)
