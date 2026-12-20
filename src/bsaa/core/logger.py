"""Registro estructurado de llamadas al LLM y a herramientas (JSONL).

Regla de oro de trazabilidad y privacidad: aquí **nunca** se escribe el texto del
prompt, la respuesta ni los argumentos de una herramienta. Se guardan metadatos
suficientes para reconstruir qué pasó: quién (run_id/thread_id), qué modelo, qué prompt,
cuántos tokens/costo/latencia, si falló, qué herramienta se usó y qué motivo de parada
tuvo la ejecución.

Cada línea es un evento independiente y se puede inspeccionar con `jq` o `tail -f`.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path


class CallLogger:
    """Escribe eventos de llamadas LLM en un archivo JSONL append-only."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    def log(
        self,
        *,
        provider: str,
        model: str | None,
        tokens_in: int,
        tokens_out: int,
        latency_ms: float,
        cost_usd: float,
        fallback: bool,
        success: bool,
        error_type: str | None,
        prompt_chars: int,
        ttft_ms: float | None = None,
        prompt_name: str | None = None,
        prompt_version: int | None = None,
        structured_schema: str | None = None,
        repair_attempt: int | None = None,
        tool_calls: list[str] | None = None,
        agent_kind: str | None = None,
        agent_run_id: str | None = None,
        agent_step: int | None = None,
        thread_id: str | None = None,
        stop_reason: str | None = None,
        rag_k: int | None = None,
        rag_hits: int | None = None,
        rag_chunk_ids: list[str] | None = None,
        rag_encontrado: bool | None = None,
    ) -> dict:
        """Agrega un evento y lo devuelve. Campos opcionales ausentes no se escriben."""
        event = {
            "request_id": uuid.uuid4().hex[:8],
            "timestamp": datetime.now(UTC).isoformat(),
            "provider": provider,
            "model": model,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "latency_ms": round(latency_ms, 1),
            "ttft_ms": ttft_ms,
            "cost_usd": cost_usd,
            "fallback": fallback,
            "success": success,
            "error_type": error_type,
            "prompt_chars": prompt_chars,
        }
        optional = {
            "prompt_name": prompt_name,
            "prompt_version": prompt_version,
            "structured_schema": structured_schema,
            "repair_attempt": repair_attempt,
            "tool_calls": tool_calls,
            "agent_kind": agent_kind,
            "agent_run_id": agent_run_id,
            "agent_step": agent_step,
            "thread_id": thread_id,
            "stop_reason": stop_reason,
            "rag_k": rag_k,
            "rag_hits": rag_hits,
            "rag_chunk_ids": rag_chunk_ids,
            "rag_encontrado": rag_encontrado,
        }
        event.update({key: value for key, value in optional.items() if value is not None})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
        return event

    def annotate(
        self,
        request_id: str,
        *,
        stop_reason: str | None = None,
        rag_encontrado: bool | None = None,
    ) -> None:
        """Agrega al último evento de `request_id` datos que se conocen al terminar.

        Solo acepta `stop_reason` y `rag_encontrado`; no es una puerta para colar texto
        sensible en el log. La escritura es atómica con `os.replace`.
        """
        fields = {"stop_reason": stop_reason, "rag_encontrado": rag_encontrado}
        fields = {key: value for key, value in fields.items() if value is not None}
        if not fields or not self.path.exists():
            return
        lines = self.path.read_text(encoding="utf-8").splitlines()
        for index in range(len(lines) - 1, -1, -1):
            event = json.loads(lines[index])
            if event.get("request_id") == request_id:
                event.update(fields)
                lines[index] = json.dumps(event, ensure_ascii=False)
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
                os.replace(tmp, self.path)
                return


class ToolLogger:
    """Escribe eventos de herramientas en JSONL, sin argumentos ni texto recuperado."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    def log(self, event: dict) -> None:
        record = {"timestamp": datetime.now(UTC).isoformat(), **event}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
