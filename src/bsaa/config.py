"""Configuración de BSAA, leída de variables de entorno y de `.env`."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    user_id: str = "docente-demo"
    # "mock" = esqueleto en memoria; "agent" = grafo LangGraph con RAG.
    agent_mode: str = "mock"

    api_token: str = "dev-token"
    host: str = "127.0.0.1"
    port: int = 8000

    checkpoints_db: Path = Path("var/checkpoints.db")
    bitacora_db: Path = Path("var/bitacora.db")

    # --- LLM / agente ---
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    llm_max_retries: int = 3
    llm_timeout_s: float = 30
    llm_log_path: Path = Path("logs/llm_calls.jsonl")
    tool_log_path: Path = Path("logs/tool_calls.jsonl")

    # --- RAG ---
    rag_k: int = 4
    rag_umbral: float = 0.60


@lru_cache
def get_settings() -> Settings:
    return Settings()
