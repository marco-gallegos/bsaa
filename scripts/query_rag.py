#!/usr/bin/env python3
"""Pregunta al índice ChromaDB y muestra los fragmentos recuperados, sin LLM.

    uv run scripts/query_rag.py "¿Qué hago ante una insolación?"
    uv run scripts/query_rag.py "alerta sísmica" -k 3
    uv run scripts/query_rag.py "..." --embedder fake --store /tmp/opencode/bsaa_chroma_fake

Solo hace retrieval: embebe la pregunta, busca los chunks más cercanos y muestra su
texto y metadatos de cita. No genera respuestas ni llama a un modelo de chat.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bsaa.knowledge.embeddings import EmbeddingError, make_embedder  # noqa: E402
from bsaa.knowledge.store import (  # noqa: E402
    COLLECTION,
    STORE_PATH,
    EmbeddingMismatch,
    open_store,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Busca fragmentos en ChromaDB para una pregunta (sin LLM)."
    )
    parser.add_argument("pregunta", nargs="+", help="Pregunta o texto a buscar.")
    parser.add_argument("-k", "--k", type=int, default=5, help="Número de fragmentos (default 5).")
    parser.add_argument("--embedder", choices=("gemini", "fake"), default="gemini")
    parser.add_argument("--store", default=STORE_PATH, help=f"Carpeta del índice ({STORE_PATH}).")
    parser.add_argument("--collection", default=COLLECTION, help=argparse.SUPPRESS)
    parser.add_argument(
        "--max-chars",
        type=int,
        default=0,
        help="Trunca cada fragmento a N caracteres (0 = texto completo).",
    )
    args = parser.parse_args(argv)
    if args.k <= 0:
        parser.error("--k debe ser positivo.")
    if args.max_chars < 0:
        parser.error("--max-chars no puede ser negativo.")

    pregunta = " ".join(args.pregunta).strip()
    try:
        store = open_store(make_embedder(args.embedder), path=args.store, name=args.collection)
        if store.count() == 0:
            print(
                "El índice está vacío: corre `uv run scripts/ingest_docs.py`.",
                file=sys.stderr,
            )
            return 2
        hits = store.search(pregunta, k=args.k)
    except (EmbeddingMismatch, EmbeddingError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    print(f"Pregunta: {pregunta}")
    print(f"Índice: {args.store} · embedder {args.embedder} · {store.count()} chunks")
    if not hits:
        print("\nSin resultados.")
        return 0

    for index, hit in enumerate(hits, start=1):
        meta = hit.metadatos
        print()
        print(
            f"[{index}] distancia={hit.distancia:.4f}  "
            f"cita={meta.get('citation', '')}  "
            f"título={meta.get('titulo', '')}"
        )
        paginas = meta.get("paginas")
        if paginas:
            print(f"    páginas: {paginas}")
        texto = hit.texto
        if args.max_chars and len(texto) > args.max_chars:
            texto = texto[: args.max_chars].rstrip() + "…"
        print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
