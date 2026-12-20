from __future__ import annotations

from bsaa.cli import main
from bsaa.config import Settings
from bsaa.service import MockAgentService


def test_run_prints_mock_answer_and_thread(capsys) -> None:
    service = MockAgentService()
    settings = Settings(user_id="docente-prueba")

    code = main(["run", "hola", "--thread", "h1"], service=service, settings=settings)

    assert code == 0
    out = capsys.readouterr().out
    assert "[mock] Recibí tu mensaje: hola" in out
    assert "thread: h1" in out
    assert "docente-prueba" in out


def test_resume_unknown_thread_returns_error(capsys) -> None:
    service = MockAgentService()
    settings = Settings(user_id="docente-prueba")

    code = main(["resume", "no-existe"], service=service, settings=settings)

    assert code == 1
    assert "Error:" in capsys.readouterr().err


def test_list_pending_empty(capsys) -> None:
    service = MockAgentService()
    settings = Settings(user_id="docente-prueba")

    code = main(["list-pending"], service=service, settings=settings)

    assert code == 0
    assert "No hay aprobaciones pendientes." in capsys.readouterr().out
