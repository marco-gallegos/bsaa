from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from bsaa.knowledge.chunking import Chunk
from bsaa.knowledge.embeddings import (
    EmbeddingCache,
    FakeEmbedder,
    GeminiEmbedder,
    doc_text,
    make_embedder,
    query_text,
)


def chunk(texto: str, **metadatos) -> Chunk:
    return Chunk("guia.pdf#0", texto, metadatos)


def cosine_distance(a: list[float], b: list[float]) -> float:
    return 1 - sum(x * y for x, y in zip(a, b, strict=True))


class FakeGenaiClient:
    def __init__(self, dim: int = 4, norm: float = 1.0) -> None:
        self.dim = dim
        self.norm = norm
        self.calls: list[dict] = []
        self.models = self

    def embed_content(self, *, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        value = self.norm / math.sqrt(self.dim)
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=[value] * self.dim) for _ in contents]
        )


def test_doc_text_and_query_text_prefixes() -> None:
    assert doc_text(chunk("Texto", titulo="Sismos", seccion="sismos")) == (
        "title: Sismos > sismos | text: Texto"
    )
    assert doc_text(chunk("Texto", titulo="Sismos")) == "title: Sismos | text: Texto"
    assert doc_text(chunk("Texto")) == "title: none | text: Texto"
    assert query_text("¿Qué hago?") == "task: search result | query: ¿Qué hago?"


def test_fake_embedder_is_normalized_and_meaningful() -> None:
    fake = FakeEmbedder(dim=64)
    query = fake.embed_query("alerta sísmica no correr")
    cercano, lejano = fake.embed_documents(
        [
            chunk("Alerta sísmica: no correr, no gritar y no empujar.", titulo="Sismos"),
            chunk("Dar Vida Suero Oral cada cinco minutos.", titulo="Deshidratación"),
        ]
    )
    assert math.isclose(math.sqrt(sum(value * value for value in query)), 1.0)
    assert cosine_distance(query, cercano) < cosine_distance(query, lejano)


def test_gemini_embedder_batches_normalizes_and_uses_cache(tmp_path) -> None:
    client = FakeGenaiClient(dim=4, norm=2.0)
    cache = EmbeddingCache(tmp_path / "embeddings.sqlite")
    embedder = GeminiEmbedder(dim=4, batch_size=2, cache=cache, client=client)

    docs = [chunk(f"texto {n}", titulo="Título") for n in range(5)]
    first = embedder.embed_documents(docs)
    second = embedder.embed_documents(docs)

    assert first == second
    assert len(first) == 5
    assert [len(call["contents"]) for call in client.calls] == [2, 2, 1]
    assert all(call["config"].output_dimensionality == 4 for call in client.calls)
    assert all(math.isclose(math.sqrt(sum(v * v for v in vector)), 1.0) for vector in first)


def test_make_embedder_rejects_unknown_name() -> None:
    assert isinstance(make_embedder("fake"), FakeEmbedder)
    with pytest.raises(ValueError, match="embedder desconocido"):
        make_embedder("otro")
