"""Tests del cliente LLM: reintentos, fallback y log JSONL."""

from __future__ import annotations

from bsaa.agents.react_agent import AgentStep
from bsaa.contracts.structured_output import generate_structured
from bsaa.core.errors import PermanentProviderError, TransientProviderError
from bsaa.core.llm_client import LLMClient, LLMResponse
from bsaa.core.logger import CallLogger
from tests.agent_helpers import FakeProvider, reply


def make_response(text: str = "ok") -> LLMResponse:
    return LLMResponse(text, "gemini", "fake-model", 10, 5, 1.0, 0.001)


def test_client_retries_transient_error(tmp_path) -> None:
    provider = FakeProvider([TransientProviderError("gemini", "429"), make_response()])
    client = LLMClient([provider], CallLogger(tmp_path / "llm.jsonl"), sleep=lambda _: None)
    response = client.generate([{"role": "user", "content": "hola"}])
    assert response.text == "ok"
    events = (tmp_path / "llm.jsonl").read_text().splitlines()
    assert len(events) == 2


def test_client_falls_back_on_permanent_error(tmp_path) -> None:
    first = FakeProvider([PermanentProviderError("gemini", "401")])
    second = FakeProvider([make_response("fallback")])
    client = LLMClient(
        [first, second],
        CallLogger(tmp_path / "llm.jsonl"),
        sleep=lambda _: None,
    )
    response = client.generate([{"role": "user", "content": "hola"}])
    assert response.text == "fallback"
    assert len(second.calls) == 1


def test_structured_output_repairs_invalid_json(tmp_path) -> None:
    provider = FakeProvider(
        [
            LLMResponse("no es json", "gemini", "fake-model", 5, 2, 1.0, 0.0),
            reply({"pensamiento": "ok", "accion": "responder", "respuesta": "Hola."}),
        ]
    )
    client = LLMClient([provider], CallLogger(tmp_path / "llm.jsonl"))

    with client.track() as usage:
        step = generate_structured(
            client,
            [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
            AgentStep,
        )

    assert step.respuesta == "Hola."
    assert usage.calls == 2
    events = (tmp_path / "llm.jsonl").read_text().splitlines()
    assert len(events) == 2
