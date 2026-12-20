#!/usr/bin/env python3
"""hit@k de la búsqueda vectorial en ChromaDB contra el golden de BSAA.

    uv run scripts/eval_retrieval.py
    uv run scripts/eval_retrieval.py --embedder fake --k 1 3 5
    uv run scripts/eval_retrieval.py --detalle

Una pregunta cuenta como acierto en k si algún hit del top-k tiene la sección esperada.
Sigue el estilo de `scripts/eval_retrieval.py` del repo de referencia, usando solo la
colección de ChromaDB como índice.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bsaa.knowledge.embeddings import make_embedder  # noqa: E402
from bsaa.knowledge.store import (  # noqa: E402
    COLLECTION,
    STORE_PATH,
    EmbeddingMismatch,
    open_store,
)

DEFAULT_GOLDEN = ROOT / "data" / "golden" / "bsaa_v1.jsonl"


def load_golden(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def expected_sections(row: dict) -> set[str]:
    sections: set[str] = set()
    for source in row.get("fuentes_esperadas", []):
        if "#" in source:
            sections.add(source.rsplit("#", 1)[1])
    return sections


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mide hit@k del retrieval sobre ChromaDB.")
    parser.add_argument("--k", type=int, nargs="+", default=[1, 3, 5])
    parser.add_argument("--golden", type=Path, default=DEFAULT_GOLDEN)
    parser.add_argument("--embedder", choices=("gemini", "fake"), default="gemini")
    parser.add_argument("--store", default=STORE_PATH, help=f"Carpeta del índice ({STORE_PATH}).")
    parser.add_argument("--collection", default=COLLECTION, help=argparse.SUPPRESS)
    parser.add_argument("--detalle", action="store_true", help="Muestra fallos y posiciones.")
    args = parser.parse_args(argv)

    try:
        store = open_store(make_embedder(args.embedder), path=args.store, name=args.collection)
    except (EmbeddingMismatch, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    if store.count() == 0:
        print(
            "El índice está vacío: corre `uv run scripts/ingest_docs.py`.",
            file=sys.stderr,
        )
        return 2

    golden = [row for row in load_golden(args.golden) if expected_sections(row)]
    if not golden:
        print("Error: el golden no tiene casos con fuentes_esperadas.", file=sys.stderr)
        return 2
    ks = sorted(set(args.k))
    k_max = ks[-1]

    recuperadas: dict[str, list[str]] = {}
    for row in golden:
        hits = store.search(row["pregunta"], k=k_max)
        recuperadas[row["id"]] = [str(hit.metadatos.get("seccion", "")) for hit in hits]

    print(f"hit@k sobre {args.golden.name} ({len(golden)} preguntas, embedder {args.embedder})")
    por_k = {k: 0 for k in ks}
    mrrs = 0.0
    for row in golden:
        esperadas = expected_sections(row)
        posicion = next(
            (
                index
                for index, seccion in enumerate(recuperadas[row["id"]][:k_max], start=1)
                if seccion in esperadas
            ),
            None,
        )
        if posicion is not None:
            mrrs += 1 / posicion
            for k in ks:
                if posicion <= k:
                    por_k[k] += 1
    for k in ks:
        print(f"  hit@{k}: {por_k[k]}/{len(golden)} = {por_k[k] / len(golden):.1%}")
    print(f"  MRR@{k_max}: {mrrs / len(golden):.3f}")

    if args.detalle:
        print(f"\nFallos en k={k_max}:")
        fallos = [
            row
            for row in golden
            if not any(
                seccion in expected_sections(row) for seccion in recuperadas[row["id"]][:k_max]
            )
        ]
        if not fallos:
            print("  (ninguno)")
        for row in fallos:
            print(f"  - {row['id']}: {row['pregunta']}")
            print(f"      esperado: {sorted(expected_sections(row))}")
            print(f"      obtenido: {recuperadas[row['id']][:3]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
