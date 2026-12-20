"""Configuración de BSAA, leída de variables de entorno y de `.env`."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="BSAA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    user_id: str = "docente-demo"
    agent_mode: str = "mock"

    api_token: str = "dev-token"
    host: str = "127.0.0.1"
    port: int = 8000

    checkpoints_db: Path = Path("var/checkpoints.db")
    bitacora_db: Path = Path("var/bitacora.db")

    gemini_api_key: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
