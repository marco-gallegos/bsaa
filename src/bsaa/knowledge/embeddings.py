"""Embeddings para ChromaDB: Gemini (con caché SQLite) o embedder falso offline.

Sigue el patrón del repo de referencia: el texto que se embebe por chunk lleva
`title: {titulo} > {seccion} | text: {texto}` y la pregunta lleva
`task: search result | query: {pregunta}`. Cada vector se guarda en una caché SQLite
por modelo, dimensión y texto para no volver a pagar chunks que no cambiaron.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import re
import sqlite3
import time
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from bsaa.config import get_settings

if TYPE_CHECKING:
    from bsaa.knowledge.chunking import Chunk

CACHE_PATH = Path(".cache") / "embeddings.sqlite"
QUOTA_BACKOFF_S = 10  # Cuota agotada (429): esperas de 10 s, 20 s, 40 s.
NORM_TOLERANCE = 1e-3
TRANSIENT_STATUS = {408, 429, 500, 502, 503, 504}

_WORD = re.compile(r"\w+")
# Palabras que no ayudan a distinguir documentos en el embedder falso.
_STOPWORDS = frozenset(
    "que con por para los las del una uno unos unas como mas pero sus este esta esto ese esa "
    "son esta hay muy sin sobre entre cuando tambien desde hasta donde cada que como cual "
    "cuando donde quien".split()
)


class EmbeddingError(RuntimeError):
    """Fallo del proveedor de embeddings después de reintentos."""


class EmbeddingProvider(Protocol):
    model: str
    dim: int

    def embed_documents(self, chunks: list[Chunk]) -> list[list[float]]: ...

    def embed_query(self, pregunta: str) -> list[float]: ...


def doc_text(chunk: Chunk) -> str:
    """Texto que se embebe por chunk: `title: {titulo} > {seccion} | text: {texto}`."""
    titulo = chunk.metadatos.get("titulo")
    seccion = chunk.metadatos.get("seccion")
    if not titulo:
        title = "none"
    elif seccion:
        title = f"{titulo} > {seccion}"
    else:
        title = titulo
    return f"title: {title} | text: {chunk.texto}"


def query_text(pregunta: str) -> str:
    """Texto que se embebe por pregunta."""
    return f"task: search result | query: {pregunta}"


def _normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector] if norm else vector


class EmbeddingCache:
    """Caché SQLite: `sha256(model|dim|texto_con_prefijo)` → vector."""

    def __init__(self, path: Path | str = CACHE_PATH) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS embeddings (key TEXT PRIMARY KEY, vector TEXT)")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    @staticmethod
    def key(model: str, dim: int, texto: str) -> str:
        return hashlib.sha256(f"{model}|{dim}|{texto}".encode()).hexdigest()

    def get_many(self, keys: list[str]) -> dict[str, list[float]]:
        if not keys:
            return {}
        found: dict[str, list[float]] = {}
        with self._connect() as db:
            for start in range(0, len(keys), 500):
                part = keys[start : start + 500]
                marks = ",".join("?" * len(part))
                rows = db.execute(
                    f"SELECT key, vector FROM embeddings WHERE key IN ({marks})", part
                )
                found.update({key: json.loads(vector) for key, vector in rows})
        return found

    def put_many(self, items: dict[str, list[float]]) -> None:
        with self._connect() as db:
            db.executemany(
                "INSERT OR REPLACE INTO embeddings (key, vector) VALUES (?, ?)",
                [(key, json.dumps(vector)) for key, vector in items.items()],
            )


def _status_code(error: Exception) -> int | None:
    code = getattr(error, "code", None) or getattr(error, "status_code", None)
    return code if isinstance(code, int) else None


class GeminiEmbedder:
    def __init__(
        self,
        model: str = "gemini-embedding-2",
        dim: int = 768,
        batch_size: int = 32,
        cache: EmbeddingCache | None = None,
        *,
        client=None,
        max_retries: int = 3,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.model = model
        self.dim = dim
        self.batch_size = batch_size
        self.cache = cache
        self.max_retries = max_retries
        self._client = client
        self._sleep = sleep

    def _setup(self) -> None:
        if self._client is not None:
            return
        from google import genai

        settings = get_settings()
        api_key = settings.gemini_api_key or os.getenv("GEMINI_API_KEY", "")
        if not api_key:
            raise EmbeddingError(
                "Falta BSAA_GEMINI_API_KEY (o GEMINI_API_KEY) para embeddings de Gemini; "
                "también puedes usar --embedder fake para probar sin red."
            )
        self._client = genai.Client(api_key=api_key)

    def embed_documents(self, chunks: list[Chunk]) -> list[list[float]]:
        return self._embed_texts([doc_text(chunk) for chunk in chunks])

    def embed_query(self, pregunta: str) -> list[float]:
        return self._embed_texts([query_text(pregunta)])[0]

    def _embed_texts(self, texts: list[str]) -> list[list[float]]:
        keys = [EmbeddingCache.key(self.model, self.dim, text) for text in texts]
        found = self.cache.get_many(keys) if self.cache else {}
        missing = list(
            dict.fromkeys(
                text for text, key in zip(texts, keys, strict=True) if key not in found
            )
        )
        new: dict[str, list[float]] = {}
        for start in range(0, len(missing), self.batch_size):
            batch = missing[start : start + self.batch_size]
            for text, vector in zip(batch, self._embed_batch(batch), strict=True):
                new[EmbeddingCache.key(self.model, self.dim, text)] = vector
        if self.cache and new:
            self.cache.put_many(new)
        found.update(new)
        return [found[key] for key in keys]

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        from google.genai import types

        self._setup()
        contents = [types.Content(parts=[types.Part(text=text)]) for text in texts]
        config = types.EmbedContentConfig(output_dimensionality=self.dim)
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = self._client.models.embed_content(
                    model=self.model, contents=contents, config=config
                )
            except Exception as error:
                last_error = error
                code = _status_code(error)
                if code in TRANSIENT_STATUS and attempt < self.max_retries:
                    base = QUOTA_BACKOFF_S if code == 429 else 1
                    self._sleep(base * 2**attempt + random.uniform(0, 0.25))
                    continue
                raise EmbeddingError(f"Fallo de embeddings de Gemini: {error}") from error
            vectors = [list(embedding.values) for embedding in response.embeddings]
            if len(vectors) != len(texts):
                raise EmbeddingError(
                    f"se pidieron {len(texts)} embeddings y llegaron {len(vectors)}"
                )
            return [
                vector
                if abs(math.sqrt(sum(value * value for value in vector)) - 1) <= NORM_TOLERANCE
                else _normalize(vector)
                for vector in vectors
            ]
        raise EmbeddingError(f"No se pudo consultar Gemini: {last_error}")


def _words(texto: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return [word for word in _WORD.findall(plain) if len(word) > 2 and word not in _STOPWORDS]


class FakeEmbedder:
    """Embedder determinista y sin red: bolsa de palabras con `hashlib`, normalizada."""

    model = "fake"

    def __init__(self, dim: int = 768) -> None:
        self.dim = dim

    def _vector(self, texto: str) -> list[float]:
        vector = [0.0] * self.dim
        for word in _words(texto):
            digest = hashlib.sha256(word.encode()).digest()
            vector[int.from_bytes(digest[:4], "big") % self.dim] += 1.0
        if not any(vector):
            vector[0] = 1.0
        return _normalize(vector)

    def embed_documents(self, chunks: list[Chunk]) -> list[list[float]]:
        return [
            self._vector(
                " ".join(
                    [
                        chunk.metadatos.get("titulo", ""),
                        chunk.metadatos.get("seccion", ""),
                        chunk.texto,
                    ]
                )
            )
            for chunk in chunks
        ]

    def embed_query(self, pregunta: str) -> list[float]:
        return self._vector(pregunta)


def make_embedder(name: str) -> EmbeddingProvider:
    """`"gemini"` (con caché en .cache/) o `"fake"` (offline)."""
    if name == "gemini":
        return GeminiEmbedder(cache=EmbeddingCache())
    if name == "fake":
        return FakeEmbedder()
    raise ValueError(f"embedder desconocido: {name!r}. Usa gemini o fake.")
