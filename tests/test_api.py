from __future__ import annotations

from fastapi.testclient import TestClient

from bsaa.api import create_app
from bsaa.config import Settings


def make_client(api_token: str = "secret-token") -> TestClient:
    settings = Settings(user_id="docente-prueba", api_token=api_token, agent_mode="mock")
    return TestClient(create_app(settings=settings))


def auth() -> dict[str, str]:
    return {"Authorization": "Bearer secret-token"}


def test_health_is_public() -> None:
    client = make_client()
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "bsaa", "agent_mode": "mock"}


def test_turns_require_token() -> None:
    client = make_client()
    response = client.post("/turns", json={"message": "hola"})
    assert response.status_code == 401


def test_turn_uses_server_side_user_and_resumes() -> None:
    client = make_client()
    response = client.post("/turns", json={"message": "hola"}, headers=auth())
    assert response.status_code == 200
    body = response.json()
    assert body["user_id"] == "docente-prueba"
    assert body["status"] == "completed"
    assert "hola" in body["answer"]
    thread_id = body["thread_id"]

    resumed = client.post(f"/threads/{thread_id}/resume", headers=auth())
    assert resumed.status_code == 200
    assert resumed.json()["thread_id"] == thread_id
    assert "retomado" in resumed.json()["answer"]


def test_pending_is_empty_for_mock() -> None:
    client = make_client()
    response = client.get("/pending", headers=auth())
    assert response.status_code == 200
    assert response.json() == []


def test_unknown_thread_returns_404() -> None:
    client = make_client()
    response = client.post("/threads/no-existe/resume", headers=auth())
    assert response.status_code == 404


def test_approval_without_pending_returns_409() -> None:
    client = make_client()
    created = client.post("/turns", json={"message": "hola"}, headers=auth()).json()
    response = client.post(
        f"/threads/{created['thread_id']}/approval",
        json={"approved": True},
        headers=auth(),
    )
    assert response.status_code == 409
