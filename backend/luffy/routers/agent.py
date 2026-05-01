"""
本地 Agent WebSocket 端点 + 状态查询。

Phase 2: 优先查 DevicePair 表验证 token；
         向后兼容旧 LUFFY_AGENT_TOKEN 硬编码（老版 exe 不会立即失效）。
"""
from __future__ import annotations

import logging
import os

import asyncio
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status, Request
from fastapi.responses import JSONResponse, StreamingResponse

from luffy.agent_registry import agent_registry

logger = logging.getLogger("luffy.agent_ws")

router = APIRouter()

HARDCODED_TOKEN = os.environ.get("LUFFY_AGENT_TOKEN", "dev-luffy-agent-token")


async def _resolve_agent(token: str) -> tuple[str | None, int | None]:
    """
    返回 (agent_id, user_id)；无效 token 返回 (None, None)。
    优先查 DevicePair DB，找不到时 fallback 到硬编码 token。
    """
    if not token:
        return None, None

    # Phase 2: DB lookup
    try:
        from luffy.database import async_session
        from luffy.models import DevicePair
        from sqlalchemy import select
        async with async_session() as db:
            result = await db.execute(
                select(DevicePair).where(DevicePair.agent_token == token, DevicePair.bound == True)  # noqa: E712
            )
            pair = result.scalars().first()
            if pair:
                return pair.agent_id, pair.user_id
    except Exception:
        logger.exception("DB token lookup failed")

    # Phase 1 fallback
    if token == HARDCODED_TOKEN:
        return "default", None

    return None, None


@router.get("/status")
async def agent_status():
    """前端轮询：是否有任意已连接的 agent（多设备时返回数量）。"""
    count = agent_registry.count()
    connected = count > 0
    return JSONResponse({
        "connected": connected,
        "count": count,
        "agent_ids": agent_registry.agent_ids(),
    })


@router.get("/events")
async def agent_events(request: Request):
    """SSE：前端订阅 agent 推送的任务进度事件。"""
    from luffy.agent_registry import subscribe_events, unsubscribe_events

    async def stream():
        q = subscribe_events()
        try:
            yield "data: {\"kind\":\"connected\"}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    payload = await asyncio.wait_for(q.get(), timeout=20.0)
                    yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
        finally:
            unsubscribe_events(q)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.websocket("/ws")
async def agent_ws(ws: WebSocket) -> None:
    token = ws.query_params.get("token") or ""
    if not token:
        auth = ws.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            token = auth[7:].strip()

    agent_id, user_id = await _resolve_agent(token)
    if not agent_id:
        await ws.close(code=status.WS_1008_POLICY_VIOLATION)
        logger.warning("agent ws rejected: bad token")
        return

    await ws.accept()
    conn = agent_registry.register(agent_id, ws, user_id=user_id)

    try:
        while True:
            payload = await ws.receive_json()
            kind = payload.get("kind", "response")
            if kind == "ping":
                await ws.send_json({"kind": "pong"})
            else:
                conn.dispatch_response(payload)
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("agent ws error: %s", agent_id)
    finally:
        agent_registry.unregister(agent_id, conn)
