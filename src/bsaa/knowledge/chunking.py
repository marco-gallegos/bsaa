"""Chunking: `Document` (una sección del manual) → `Chunk` indexable en ChromaDB.

Se estima un token cada 4 caracteres y se respetan párrafos, líneas y oraciones antes
de cortar por palabras. La sección nunca se mezcla con otra: todos los chunks heredan
`seccion`, `titulo`, páginas y `citation` de su `Document`.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from bsaa.knowledge.ingest import Document

SEPARATORS = ("\n\n", "\n", ". ")
CHUNK_TOKENS = 400  # Mismo tamaño por defecto que el repo de referencia.

_WORD = re.compile(r"\S+")


@dataclass(frozen=True)
class Chunk:
    chunk_id: str  # f"{doc_id}#{n}" con n continuo por archivo
    texto: str
    metadatos: dict


def estimate_tokens(texto: str) -> int:
    return math.ceil(len(texto) / 4)


def _split_tokens(texto: str, max_tokens: int) -> list[str]:
    """Último recurso: corta por palabras sin pasar de `max_tokens`."""
    pieces: list[str] = []
    current = ""
    for word in _WORD.findall(texto):
        while estimate_tokens(word) > max_tokens:
            if current:
                pieces.append(current)
                current = ""
            limit = max_tokens * 4
            pieces.append(word[:limit])
            word = word[limit:]
        candidate = f"{current} {word}" if current else word
        if estimate_tokens(candidate) > max_tokens:
            if current:
                pieces.append(current)
            current = word
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def split_recursivo(texto: str, max_tokens: int) -> list[str]:
    """Parte por `\\n\\n` → `\\n` → `. ` y, como último recurso, por tokens."""
    texto = texto.strip()
    if not texto:
        return []
    if estimate_tokens(texto) <= max_tokens:
        return [texto]
    for sep in SEPARATORS:
        if sep not in texto:
            continue
        parts = [part for part in texto.split(sep) if part.strip()]
        result: list[str] = []
        current = ""
        for part in parts:
            piece = part + "." if sep == ". " and not part.endswith(".") else part
            candidate = f"{current}{sep if sep != '. ' else ' '}{piece}" if current else piece
            if estimate_tokens(candidate) <= max_tokens:
                current = candidate
                continue
            if current:
                result.append(current.strip())
            if estimate_tokens(piece) <= max_tokens:
                current = piece
            else:
                result.extend(split_recursivo(piece, max_tokens))
                current = ""
        if current.strip():
            result.append(current.strip())
        return result
    return _split_tokens(texto, max_tokens)


def _chunks(doc: Document, pieces: list[str]) -> list[Chunk]:
    chunks: list[Chunk] = []
    for n, texto in enumerate(pieces):
        metadatos = {**doc.metadatos, "doc_id": doc.doc_id, "n": n}
        chunks.append(Chunk(f"{doc.doc_id}#{n}", texto, metadatos))
    return chunks


def chunk_document(doc: Document, max_tokens: int = CHUNK_TOKENS) -> list[Chunk]:
    """Parte un `Document` en chunks que conservan todos sus metadatos."""
    if max_tokens <= 0:
        raise ValueError("max_tokens debe ser positivo")
    return _chunks(doc, split_recursivo(doc.texto, max_tokens))


def chunk_file(docs: list[Document], max_tokens: int = CHUNK_TOKENS) -> list[Chunk]:
    """Chunks de todas las secciones de un archivo, con `n` continuo y `chunk_id` único."""
    chunks: list[Chunk] = []
    for doc in docs:
        for chunk in chunk_document(doc, max_tokens):
            n = len(chunks)
            chunks.append(Chunk(f"{doc.doc_id}#{n}", chunk.texto, {**chunk.metadatos, "n": n}))
    return chunks
