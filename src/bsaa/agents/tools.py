"""Ejecución de herramientas con política, timeout, reintentos y log de trazabilidad.

Adaptado de `agents/tools.py` del repo de referencia. En el MVP solo hay herramientas de
lectura (`consultar_protocolo`), pero la política ya distingue lectura/escritura para que
las escrituras con aprobación humana se agreguen sin rehacer el runner.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ValidationError

from bsaa.contracts.tool_schemas import tool_error
from bsaa.core.logger import ToolLogger

if TYPE_CHECKING:
    from bsaa.contracts.tool_schemas import ToolSpec
    from bsaa.core.llm_client import ToolCall

Permiso = Literal["lectura", "escritura", "peligrosa"]
Rol = Literal["lectura", "operador"]
Aprobador = Callable[[str, dict], bool]

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ToolPolicy:
    permiso: Permiso
    timeout_s: float = 30
    idempotente: bool = True
    max_llamadas: int = 3


# Política explícita por herramienta. Una herramienta desconocida se trata como
# peligrosa y se niega (default seguro).
POLITICAS: dict[str, ToolPolicy] = {
    "consultar_protocolo": ToolPolicy("lectura", timeout_s=30, max_llamadas=3),
}
ROLES: dict[Rol, set[Permiso]] = {"lectura": {"lectura"}, "operador": {"lectura", "escritura"}}
SIN_POLITICA = ToolPolicy("peligrosa")
BACKOFF_BASE_S = 0.5


class TransientToolError(Exception):
    """La herramienta falló de forma pasajera (red, timeout)."""


def _invalid_args(error: ValidationError) -> str:
    parts = []
    for err in error.errors():
        where = ".".join(str(part) for part in err["loc"])
        parts.append(f"{where}: {err['msg']}" if where else err["msg"])
    return "Argumentos inválidos: " + "; ".join(parts)


def _normalize(result: dict) -> dict:
    if isinstance(result.get("error"), str):
        return tool_error("negocio", result["error"])
    return result


class ToolRunner:
    """Filtro entre el modelo y los handlers; nunca lanza hacia el grafo."""

    def __init__(
        self,
        tools: list[ToolSpec],
        *,
        rol: Rol = "lectura",
        politicas: dict[str, ToolPolicy] = POLITICAS,
        sleep: Callable[[float], None] = time.sleep,
        retries: int = 2,
        log_path: Path | str | None = None,
        request_id: str | None = None,
        aprobar: Aprobador | None = None,
    ) -> None:
        self.tools = {tool.name: tool for tool in tools}
        self.request_id = request_id or uuid.uuid4().hex
        self.rol = rol
        self.politicas = politicas
        self.sleep = sleep
        self.retries = retries
        self.logger = ToolLogger(log_path) if log_path else None
        self.aprobar = aprobar
        self.eventos: list[dict] = []
        self._llamadas: Counter[str] = Counter()

    def politica(self, name: str) -> ToolPolicy:
        return self.politicas.get(name, SIN_POLITICA)

    def permitida(self, name: str) -> bool:
        return self.politica(name).permiso in ROLES[self.rol]

    def execute(
        self,
        call: ToolCall,
        *,
        run_id: str | None = None,
        agent_step: int | None = None,
    ) -> dict:
        """Ejecuta una llamada y regresa el mensaje `tool`; nunca lanza."""
        result = self._run(
            call.name,
            call.arguments or "{}",
            run_id=run_id,
            agent_step=agent_step,
        )
        return {
            "role": "tool",
            "tool_call_id": call.id,
            "content": json.dumps(result, ensure_ascii=False),
        }

    def call(self, name: str, arguments: dict) -> dict:
        return self._run(name, arguments)

    def _run(
        self,
        name: str,
        arguments: str | dict,
        *,
        run_id: str | None = None,
        agent_step: int | None = None,
    ) -> dict:
        started = time.perf_counter()
        spec = self.tools.get(name)
        if spec is None:
            disponibles = ", ".join(sorted(self.tools))
            result = tool_error(
                "validacion", f"La herramienta {name} no existe", sugerencia=f"Usa: {disponibles}"
            )
            return self._record(
                name, result, intentos=0, started=started, run_id=run_id, agent_step=agent_step
            )
        policy = self.politica(name)
        if not self.permitida(name):
            result = tool_error(
                "permiso",
                f"El rol {self.rol} no puede usar {name} (permiso: {policy.permiso})",
                sugerencia="Explica al usuario que no tienes permiso para esa acción.",
            )
            return self._record(
                name, result, intentos=0, started=started, run_id=run_id, agent_step=agent_step
            )
        if self._llamadas[name] >= policy.max_llamadas:
            result = tool_error(
                "limite",
                f"{name} ya se usó {policy.max_llamadas} veces en esta ejecución",
                sugerencia="Responde con lo que ya tienes.",
            )
            return self._record(
                name, result, intentos=0, started=started, run_id=run_id, agent_step=agent_step
            )
        self._llamadas[name] += 1

        try:
            args = (
                spec.args_model.model_validate(arguments)
                if isinstance(arguments, dict)
                else spec.args_model.model_validate_json(arguments)
            )
        except ValidationError as error:
            result = tool_error("validacion", _invalid_args(error), reintentable=True)
            return self._record(
                name, result, intentos=0, started=started, run_id=run_id, agent_step=agent_step
            )

        if self.aprobar and policy.permiso == "escritura":
            if not self.aprobar(name, args.model_dump()):
                result = tool_error("permiso", f"El usuario rechazó {name}")
                return self._record(
                    name,
                    result,
                    intentos=0,
                    aprobada=False,
                    started=started,
                    run_id=run_id,
                    agent_step=agent_step,
                )

        intentos = 0
        while True:
            intentos += 1
            try:
                result = _normalize(self._with_timeout(spec, args, policy.timeout_s))
                return self._record(
                    name,
                    result,
                    intentos=intentos,
                    started=started,
                    run_id=run_id,
                    agent_step=agent_step,
                )
            except (FutureTimeoutError, TransientToolError) as error:
                motivo = (
                    f"{name} no respondió en {policy.timeout_s} s"
                    if isinstance(error, FutureTimeoutError)
                    else f"{name} falló de forma transitoria: {error}"
                )
                if not policy.idempotente or intentos > self.retries:
                    result = tool_error("transitorio", motivo, reintentable=policy.idempotente)
                    return self._record(
                        name,
                        result,
                        intentos=intentos,
                        started=started,
                        run_id=run_id,
                        agent_step=agent_step,
                    )
                self.sleep(BACKOFF_BASE_S * 2 ** (intentos - 1))
            except Exception:
                logger.warning("La herramienta %s falló", name, exc_info=True)
                result = tool_error("permanente", f"La herramienta {name} falló")
                return self._record(
                    name,
                    result,
                    intentos=intentos,
                    started=started,
                    run_id=run_id,
                    agent_step=agent_step,
                )

    def _with_timeout(self, spec: ToolSpec, args: BaseModel, timeout_s: float) -> dict:
        kwargs = {"request_id": self.request_id} if spec.needs_request_id else {}
        pool = ThreadPoolExecutor(max_workers=1)
        try:
            return pool.submit(spec.handler, args, **kwargs).result(timeout=timeout_s)
        finally:
            pool.shutdown(wait=False)

    def _record(
        self,
        name: str,
        result: dict,
        intentos: int,
        *,
        aprobada: bool | None = None,
        started: float | None = None,
        run_id: str | None = None,
        agent_step: int | None = None,
    ) -> dict:
        error = result.get("error")
        resultados = result.get("resultados")
        evento = {
            "request_id": self.request_id,
            "tool_name": name,
            "tool_permiso": self.politica(name).permiso,
            "tool_resultado": error["tipo"] if isinstance(error, dict) else "ok",
            "tool_intentos": intentos,
            "tool_latency_ms": round((time.perf_counter() - started) * 1000, 1)
            if started
            else None,
        }
        if aprobada is not None:
            evento["tool_aprobada"] = aprobada
        if run_id:
            evento["agent_run_id"] = run_id
        if agent_step is not None:
            evento["agent_step"] = agent_step
        if isinstance(resultados, list):
            evento["rag_hits"] = len(resultados)
            evento["rag_refs"] = [item.get("ref") for item in resultados if item.get("ref")]
        evento = {key: value for key, value in evento.items() if value is not None}
        self.eventos.append(evento)
        logger.info("herramienta %s", evento)
        if self.logger:
            self.logger.log(evento)
        return result
