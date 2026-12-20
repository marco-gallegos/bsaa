"""CLI de BSAA. Interfaz de desarrollo y revisión; comparte `AgentService` con el API."""

from __future__ import annotations

import argparse
import sys

from bsaa.config import Settings, get_settings
from bsaa.service import (
    AgentService,
    NoPendingApprovalError,
    ThreadNotFoundError,
    create_service,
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
    run.add_argument("--verbose", action="store_true", help="Muestra la traza paso a paso.")

    resume = sub.add_parser("resume", help="Retoma un hilo desde su último paso.")
    resume.add_argument("thread_id", metavar="ID")
    resume.add_argument("--verbose", action="store_true", help="Muestra la traza paso a paso.")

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
    api.add_argument("--host", help="Host de escucha (por defecto HOST).")
    api.add_argument("--port", type=int, help="Puerto de escucha (por defecto PORT).")
    api.add_argument("--reload", action="store_true", help="Recarga automática en desarrollo.")

    return parser


def _print_event(kind: str, data: dict) -> None:
    """Muestra eventos del grafo en vivo cuando se pasa `--verbose`."""
    if kind == "inicio":
        print(f"{GRAY}[inicio] run={data.get('run_id')} thread={data.get('thread_id')}{RESET}")
    elif kind == "reanudada":
        print(f"{GRAY}[reanudada] run={data.get('run_id')} pasos={data.get('pasos')}{RESET}")
    elif kind == "decision":
        if data.get("sin_paso"):
            print(f"{GRAY}[decisión] fin por presupuesto: {data.get('motivo')}{RESET}")
        else:
            n = data.get("n")
            destino = data.get("herramienta") or "responder"
            print(f"{GRAY}[paso {n} · decisión] {data.get('accion')} -> {destino}{RESET}")
            if data.get("pensamiento"):
                print(f"{GRAY}  pensamiento: {data['pensamiento']}{RESET}")
    elif kind == "herramienta":
        n = data.get("n")
        herr = data.get("herramienta")
        args_json = data.get("argumentos_json")
        print(f"{GRAY}[paso {n} · herramienta] {herr} {args_json}{RESET}")
    elif kind == "observacion":
        n = data.get("n")
        obs = str(data.get("observacion"))
        if len(obs) > 400:
            obs = obs[:400] + "…"
        print(f"{GRAY}[paso {n} · observación] {obs}{RESET}")
    elif kind == "error":
        detail = f": {data['detail']}" if data.get("detail") else ""
        print(f"{GRAY}[error] {data.get('error')}{detail}{RESET}")
    elif kind == "fin":
        res = data.get("resultado")
        if res is not None:
            print(
                f"{GRAY}[fin] motivo={res.motivo} llamadas={res.llamadas} "
                f"tokens={res.tokens} costo=${res.cost_usd:.5f} "
                f"latencia={res.latency_ms:.0f}ms{RESET}"
            )


def _print_response(response, *, show_thread: bool = True, verbose: bool = False) -> None:
    if response.answer:
        print(response.answer)
    elif response.stop_reason:
        print(f"[sin respuesta: {response.stop_reason}]")
    if verbose and response.trace:
        for index, paso in enumerate(response.trace, start=1):
            print(f"{GRAY}paso {index}: {paso.get('accion')} · {paso.get('herramienta')}{RESET}")
            if paso.get("pensamiento"):
                print(f"{GRAY}  pensamiento: {paso['pensamiento']}{RESET}")
            if paso.get("observacion"):
                observacion = str(paso["observacion"])
                if len(observacion) > 500:
                    observacion = observacion[:500] + "…"
                print(f"{GRAY}  observación: {observacion}{RESET}")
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

    verbose = bool(getattr(args, "verbose", False))
    live_events = service is None and verbose and settings.agent_mode != "mock"
    svc = service or create_service(settings, on_event=_print_event if live_events else None)

    try:
        if args.command == "run":
            response = svc.run_turn(user_id, args.message, args.thread)
            _print_response(response, verbose=verbose and not live_events)
            return 0
        if args.command == "resume":
            response = svc.resume(user_id, args.thread_id)
            _print_response(response, verbose=verbose and not live_events)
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
