"""结构化 JSON 日志 — API 入口/出口/RPC/错误 统一 request_id 追踪"""
from __future__ import annotations

import json
import logging
import time
import uuid
from contextvars import ContextVar

_logger = logging.getLogger("jvlang.structured")

_request_id_ctx: ContextVar[str] = ContextVar("request_id", default="")


def set_request_id(rid: str | None = None) -> str:
    rid = rid or uuid.uuid4().hex[:12]
    _request_id_ctx.set(rid)
    return rid


def get_request_id() -> str:
    return _request_id_ctx.get() or "-"


def _emit(kind: str, **fields):
    payload = {
        "ts": int(time.time() * 1000),
        "rid": get_request_id(),
        "kind": kind,
        **fields,
    }
    _logger.info(json.dumps(payload, ensure_ascii=False))


def api_request(method: str, path: str):
    _emit("api_request", method=method, path=path)


def api_response(status: int, duration_ms: int):
    _emit("api_response", status=status, duration_ms=duration_ms)


def rpc_call(method: str, agent_id: str):
    _emit("rpc_call", rpc_method=method, agent_id=agent_id)


def rpc_done(method: str, duration_ms: int, error: str = ""):
    _emit("rpc_done", rpc_method=method, duration_ms=duration_ms, error=error)


def task_event(task_id: int, task_type: str, status: str, msg: str = ""):
    _emit("task", task_id=task_id, task_type=task_type, status=status, msg=msg)
