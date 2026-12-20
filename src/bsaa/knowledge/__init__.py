"""Conocimiento: ingesta del manual PDF a ChromaDB, chunking y embeddings.

Misma estructura que el repo de referencia (`ingest`, `chunking`, `embeddings`, `store`),
con el corpus escolar de BSAA. La única salida persistente es la colección de ChromaDB.
"""

from bsaa.knowledge.chunking import Chunk, chunk_document, chunk_file, split_recursivo
from bsaa.knowledge.embeddings import (
    EmbeddingCache,
    EmbeddingError,
    EmbeddingProvider,
    FakeEmbedder,
    GeminiEmbedder,
    doc_text,
    make_embedder,
    query_text,
)
from bsaa.knowledge.ingest import (
    DOCUMENTO,
    VERSION,
    Document,
    IngestError,
    Section,
    extract_sections,
    load_dir,
    load_path,
    read_pdf_info,
)
from bsaa.knowledge.store import (
    COLLECTION,
    STORE_PATH,
    EmbeddingMismatch,
    Hit,
    VectorStore,
    build_where,
    delete_store,
    open_store,
)

__all__ = [
    "COLLECTION",
    "DOCUMENTO",
    "STORE_PATH",
    "VERSION",
    "Chunk",
    "Document",
    "EmbeddingCache",
    "EmbeddingError",
    "EmbeddingMismatch",
    "EmbeddingProvider",
    "FakeEmbedder",
    "GeminiEmbedder",
    "Hit",
    "IngestError",
    "Section",
    "VectorStore",
    "build_where",
    "chunk_document",
    "chunk_file",
    "delete_store",
    "doc_text",
    "extract_sections",
    "load_dir",
    "load_path",
    "make_embedder",
    "open_store",
    "query_text",
    "read_pdf_info",
    "split_recursivo",
]
