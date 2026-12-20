"""Tests del servicio LangGraph: mismo contrato que el mock."""

from __future__ import annotations

from langgraph.checkpoint.memory import InMemorySaver

from bsaa.agents.service import LangGraphAgentService
from bsaa.config import Settings
from bsaa.core.llm_client import LLMClient
from bsaa.core.logger import CallLogger
from bsaa.service import ThreadNotFoundError, create_service
from tests.agent_helpers import FakeProvider, answer, reply, use_tool
from tests.test_grafo_react import make_store, make_tool


def make_service(tmp_path, script) -> LangGraphAgentService:
    provider = FakeProvider([reply(item) if isinstance(item, dict) else item for item in script])
    client = LLMClient([provider], CallLogger(tmp_path / "llm.jsonl"))
    store = make_store()
    tool = make_tool(store)
    settings = Settings(
        agent_mode="agent",
        user_id="docente-prueba",
        checkpoints_db=tmp_path / "checkpoints.db",
        tool_log_path=tmp_path / "tools.jsonl",
        llm_log_path=tmp_path / "llm.jsonl",
    )
    return LangGraphAgentService(
        settings,
        client=client,
        tools=[tool],
        checkpointer=InMemorySaver(),
    )


def test_service_run_turn_returns_answer_and_trace(tmp_path) -> None:
    service = make_service(
        tmp_path,
        [
            use_tool("consultar_protocolo", consulta="insolación"),
            answer("Lleva al alumno a la sombra."),
        ],
    )
    response = service.run_turn("docente-prueba", "¿Insolación?", thread_id="h1")
    assert response.thread_id == "h1"
    assert response.status == "completed"
    assert response.answer == "Lleva al alumno a la sombra."
    assert response.stop_reason == "respuesta"
    assert response.trace and response.trace[0]["herramienta"] == "consultar_protocolo"
    assert service.list_pending("docente-prueba") == []


def test_service_resume_unknown_thread(tmp_path) -> None:
    service = make_service(tmp_path, [])
    try:
        service.resume("docente-prueba", "no-existe")
    except ThreadNotFoundError:
        pass
    else:
        raise AssertionError("Debió lanzar ThreadNotFoundError")


def test_factory_selects_mock_by_default() -> None:
    service = create_service(Settings(agent_mode="mock"))
    assert service.__class__.__name__ == "MockAgentService"
