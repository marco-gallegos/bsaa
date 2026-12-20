from __future__ import annotations

import pytest

from bsaa.knowledge.chunking import Chunk
from bsaa.knowledge.embeddings import FakeEmbedder
from bsaa.knowledge.ingest import Document
from bsaa.knowledge.store import EmbeddingMismatch, build_where, delete_store, open_store


def make_doc(doc_id: str = "guia.pdf") -> Document:
    return Document(doc_id=doc_id, texto="", metadatos={"doc_id": doc_id, "hash": "hash-1"})


def make_chunk(
    doc_id: str,
    n: int,
    texto: str,
    *,
    seccion: str,
    titulo: str,
) -> Chunk:
    return Chunk(
        f"{doc_id}#{n}",
        texto,
        {
            "doc_id": doc_id,
            "n": n,
            "fuente": doc_id,
            "tipo_doc": "guia_escolar",
            "titulo": titulo,
            "seccion": seccion,
            "paginas": "86",
            "hash": "hash-1",
            "citation": f"guia-escolar/v1.md#{seccion}",
        },
    )


def test_store_indexes_searches_and_returns_metadata(tmp_path) -> None:
    store = open_store(FakeEmbedder(dim=64), path=str(tmp_path / "chroma"))
    chunks = [
        make_chunk(
            "guia.pdf",
            0,
            "Alerta sísmica: no correr, no gritar y no empujar.",
            seccion="sismos",
            titulo="Sismos",
        ),
        make_chunk(
            "guia.pdf",
            1,
            "Dar Vida Suero Oral cada cinco minutos.",
            seccion="deshidratacion",
            titulo="Deshidratación",
        ),
    ]

    assert store.index_document(make_doc(), chunks) == 2
    assert store.stored_hash("guia.pdf") == "hash-1"
    assert store.stored_hash("otro.pdf") is None

    hits = store.search("alerta sísmica no correr", k=2)
    assert hits[0].metadatos["seccion"] == "sismos"
    assert hits[0].metadatos["citation"] == "guia-escolar/v1.md#sismos"
    assert hits[0].distancia <= hits[1].distancia

    only_sismos = store.search("cualquier cosa", k=5, where=build_where(seccion="sismos"))
    assert [hit.metadatos["seccion"] for hit in only_sismos] == ["sismos"]


def test_store_reindex_replaces_document_and_detects_embedder_mismatch(tmp_path) -> None:
    path = str(tmp_path / "chroma")
    store = open_store(FakeEmbedder(dim=64), path=path)
    first = [make_chunk("guia.pdf", 0, "Texto viejo.", seccion="sismos", titulo="Sismos")]
    store.index_document(make_doc(), first)
    second = [
        make_chunk("guia.pdf", 0, "Texto nuevo.", seccion="sismos", titulo="Sismos"),
        make_chunk("guia.pdf", 1, "Otro texto.", seccion="alergias", titulo="Alergias"),
    ]
    assert store.index_document(make_doc(), second) == 2
    assert store.count() == 2

    with pytest.raises(EmbeddingMismatch):
        open_store(FakeEmbedder(dim=32), path=path)

    delete_store(path)
    reopened = open_store(FakeEmbedder(dim=64), path=path)
    assert reopened.count() == 0
