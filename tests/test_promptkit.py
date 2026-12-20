"""Tests del registry de prompts versionados (copia adaptada del repo de referencia)."""

from __future__ import annotations

from pathlib import Path

import pytest

from bsaa.prompting import PromptKit, PromptNotFoundError

ROOT = Path(__file__).resolve().parents[1]


def test_active_prompt_loads_and_renders() -> None:
    kit = PromptKit(ROOT / "prompts")
    prompt = kit.get("bsaa_agent")
    assert prompt.version == 1
    assert prompt.name == "bsaa_agent"
    messages = prompt.render(
        tools="- consultar_protocolo: busca",
        pregunta="¿Insolación?",
        historial="",
        traza="",
    )
    assert [message["role"] for message in messages] == ["system", "user"]
    assert "consultar_protocolo" in messages[0]["content"]
    assert "¿Insolación?" in messages[1]["content"]


def test_missing_prompt_raises() -> None:
    kit = PromptKit(ROOT / "prompts")
    with pytest.raises(PromptNotFoundError):
        kit.get("no_existe")
    with pytest.raises(PromptNotFoundError):
        kit.get("bsaa_agent", version=99)
