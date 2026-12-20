"""CLI de BSAA. Interfaz de desarrollo y revisión; comparte `AgentService` con el API."""

from __future__ import annotations

import argparse
import sys

from bsaa.config import Settings, get_settings
from bsaa.service import (
    AgentService,
    MockAgentService,
    NoPendingApprovalError,
    ThreadNotFoundError,
)

GRAY = "\033[90m"
RESET = "\033[0m"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bsaa",
        description="BSAA — asistente para docentes de educación básica.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Envía un turno a la docente.")
    run.add_argument("message", help="Mensaje de la docente.")
    run.add_argument("--thread", metavar="ID", help="Hilo lógico existente o nuevo.")

    resume = sub.add_parser("resume", help="Retoma un hilo desde su último paso.")
    resume.add_argument("thread_id", metavar="ID")

    approve = sub.add_parser("approve", help="Aprueba o rechaza una escritura pendiente.")
    approve.add_argument("thread_id", metavar="ID")
    approve.add_argument(
        "--decision",
        choices=("approve", "reject"),
        default="approve",
        help="Aprobar (por defecto) o rechazar la escritura pendiente.",
    )
    approve.add_argument("--reason", help="Motivo opcional de la decisión.")

    sub.add_parser("list-pending", help="Lista las escrituras esperando aprobación.")

    api = sub.add_parser("api", help="Levanta la API HTTP (FastAPI + Uvicorn).")
    api.add_argument("--host", help="Host de escucha (por defecto BSAA_HOST).")
    api.add_argument("--port", type=int, help="Puerto de escucha (por defecto BSAA_PORT).")
    api.add_argument("--reload", action="store_true", help="Recarga automática en desarrollo.")

    return parser


def _print_response(response, *, show_thread: bool = True) -> None:
    print(response.answer)
    if show_thread:
        print(
            f"{GRAY}thread: {response.thread_id} · user: {response.user_id} · "
            f"status: {response.status}{RESET}"
        )


def _run_api(args: argparse.Namespace, settings: Settings) -> int:
    import uvicorn

    host = args.host or settings.host
    port = args.port or settings.port
    uvicorn.run("bsaa.api:app", host=host, port=port, reload=args.reload)
    return 0


def main(
    argv: list[str] | None = None,
    *,
    service: AgentService | None = None,
    settings: Settings | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    settings = settings or get_settings()
    user_id = settings.user_id

    if args.command == "api":
        return _run_api(args, settings)

    svc = service or MockAgentService()

    try:
        if args.command == "run":
            response = svc.run_turn(user_id, args.message, args.thread)
            _print_response(response)
            return 0
        if args.command == "resume":
            response = svc.resume(user_id, args.thread_id)
            _print_response(response)
            return 0
        if args.command == "approve":
            response = svc.approve(user_id, args.thread_id, approved=args.decision == "approve")
            _print_response(response)
            return 0
        if args.command == "list-pending":
            pending = svc.list_pending(user_id)
            if not pending:
                print("No hay aprobaciones pendientes.")
                return 0
            for item in pending:
                print(f"{item.thread_id} · {item.tool_name} · {item.summary}")
            return 0
    except (ThreadNotFoundError, NoPendingApprovalError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 1
