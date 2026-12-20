#!/usr/bin/env python3
"""Ingesta idempotente del manual PDF a ChromaDB (única salida persistente).

    uv run scripts/ingest_docs.py
    uv run scripts/ingest_docs.py --embedder fake
    uv run scripts/ingest_docs.py --rebuild

Por archivo: si no está en el índice, lo indexa; si está con el mismo `hash`, lo salta;
si cambió, lo borra y lo reindexa. Un error en un archivo no detiene a los demás.
Sigue el contrato del `scripts/ingest_docs.py` del repo de referencia.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bsaa.knowledge.chunking import chunk_file  # noqa: E402
from bsaa.knowledge.embeddings import make_embedder  # noqa: E402
from bsaa.knowledge.ingest import IngestError, corpus_files, load_path  # noqa: E402
from bsaa.knowledge.store import (  # noqa: E402
    COLLECTION,
    STORE_PATH,
    EmbeddingMismatch,
    delete_store,
    open_store,
)

DEFAULT_PDF = ROOT / "Guia-de-Intervencion-para-Situaciones-de-Emergencia-Crisis.pdf"


def plural(n: int, singular: str, plural_form: str) -> str:
    return f"{n} {singular if n == 1 else plural_form}"


def summary(
    archivos: int, nuevos: int, modificados: int, sin_cambios: int, chunks: int, errores: int
) -> str:
    return " · ".join(
        [
            f"ingesta: {plural(archivos, 'archivo', 'archivos')}",
            plural(nuevos, "nuevo", "nuevos"),
            plural(modificados, "modificado", "modificados"),
            f"{sin_cambios} sin cambios",
            plural(chunks, "chunk", "chunks"),
            plural(errores, "error", "errores"),
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Indexa el manual PDF en ChromaDB.")
    parser.add_argument(
        "root",
        nargs="?",
        type=Path,
        default=DEFAULT_PDF,
        help="PDF a ingerir o carpeta con PDFs.",
    )
    parser.add_argument("--embedder", choices=("gemini", "fake"), default="gemini")
    parser.add_argument("--rebuild", action="store_true", help="Borra el índice y reindexa todo.")
    parser.add_argument("--store", default=STORE_PATH, help=f"Carpeta del índice ({STORE_PATH}).")
    parser.add_argument("--collection", default=COLLECTION, help=argparse.SUPPRESS)
    parser.add_argument("--max-tokens", type=int, default=None, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    root = args.root.resolve()
    if not root.exists():
        print(f"Error: no existe {root}", file=sys.stderr)
        return 1
    if root.is_file():
        base = root.parent
        files = [root]
    else:
        base = root
        files = corpus_files(root)

    if args.rebuild:
        delete_store(args.store, args.collection)
    try:
        store = open_store(make_embedder(args.embedder), path=args.store, name=args.collection)
    except (EmbeddingMismatch, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    nuevos = modificados = sin_cambios = chunks = errores = 0
    for path in files:
        try:
            docs = load_path(path, base)
            if not docs:
                continue
            doc = docs[0]
            stored = store.stored_hash(doc.doc_id)
            if stored == doc.metadatos["hash"]:
                sin_cambios += 1
                continue
            extra = {"max_tokens": args.max_tokens} if args.max_tokens is not None else {}
            chunks += store.index_document(doc, chunk_file(docs, **extra))
            if stored is None:
                nuevos += 1
            else:
                modificados += 1
        except IngestError as error:
            errores += 1
            print(f"Error en {path.relative_to(base)}: {error}", file=sys.stderr)
        except Exception as error:  # Un archivo con problemas no detiene la ingesta.
            errores += 1
            print(f"Error en {path.relative_to(base)}: {error}", file=sys.stderr)

    print(summary(len(files), nuevos, modificados, sin_cambios, chunks, errores))
    return 1 if errores else 0


if __name__ == "__main__":
    raise SystemExit(main())
