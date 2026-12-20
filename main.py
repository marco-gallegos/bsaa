"""Entrada principal de BSAA: CLI (`uv run main.py ...`) y API (`--help` para ver comandos).

Ejemplos:
    uv run main.py run "¿Qué hago ante una insolación?"
    uv run main.py resume t-1234
    uv run main.py approve t-1234 --decision approve
    uv run main.py list-pending
    uv run main.py api --reload
"""

from __future__ import annotations

import sys

from bsaa.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
