"""API HTTP de BSAA (FastAPI). Capa delgada sobre `AgentService`."""

import secrets
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status

from bsaa.config import Settings, get_settings
from bsaa.contracts import ApprovalRequest, HealthResponse, PendingAction, TurnRequest, TurnResponse
from bsaa.service import (
    AgentService,
    NoPendingApprovalError,
    ThreadNotFoundError,
    create_service,
)


def _get_settings(request: Request) -> Settings:
    return request.app.state.settings


def _get_service(request: Request) -> AgentService:
    return request.app.state.service


def _require_user(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
    x_api_token: Annotated[str | None, Header()] = None,
) -> str:
    settings = _get_settings(request)
    token: str | None = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    elif x_api_token:
        token = x_api_token.strip()

    if not token or not secrets.compare_digest(token, settings.api_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o ausente.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    # El token se mapea en el servidor al docente; nunca viene en argumentos del LLM.
    return settings.user_id


def create_app(
    settings: Settings | None = None,
    service: AgentService | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    service = service or create_service(settings)

    app = FastAPI(title="BSAA API", version="0.1.0")
    app.state.settings = settings
    app.state.service = service

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(agent_mode=settings.agent_mode)

    @app.post("/turns", response_model=TurnResponse)
    def create_turn(
        request: TurnRequest,
        user_id: Annotated[str, Depends(_require_user)],
        svc: Annotated[AgentService, Depends(_get_service)],
    ) -> TurnResponse:
        return svc.run_turn(user_id, request.message, request.thread_id)

    @app.get("/pending", response_model=list[PendingAction])
    def list_pending(
        user_id: Annotated[str, Depends(_require_user)],
        svc: Annotated[AgentService, Depends(_get_service)],
    ) -> list[PendingAction]:
        return svc.list_pending(user_id)

    @app.post("/threads/{thread_id}/resume", response_model=TurnResponse)
    def resume_thread(
        thread_id: str,
        user_id: Annotated[str, Depends(_require_user)],
        svc: Annotated[AgentService, Depends(_get_service)],
    ) -> TurnResponse:
        try:
            return svc.resume(user_id, thread_id)
        except ThreadNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    @app.post("/threads/{thread_id}/approval", response_model=TurnResponse)
    def decide_approval(
        thread_id: str,
        request: ApprovalRequest,
        user_id: Annotated[str, Depends(_require_user)],
        svc: Annotated[AgentService, Depends(_get_service)],
    ) -> TurnResponse:
        try:
            return svc.approve(user_id, thread_id, approved=request.approved)
        except ThreadNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except NoPendingApprovalError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return app


app = create_app()
