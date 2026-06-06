"""
本地 Agent WebSocket 端点 + 状态查询。

Phase 2: 优先查 DevicePair 表验证 token；
         向后兼容旧 JVLANG_AGENT_TOKEN 硬编码（老版 exe 不会立即失效）。
"""
from __future__ import annotations

import logging
import os

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status, Request
from fastapi.responses import JSONResponse, StreamingResponse

from jvlang.agent_registry import agent_registry
from jvlang.models import User
from jvlang.routers.auth import get_current_user, _verify_token

logger = logging.getLogger("jvlang.agent_ws")

router = APIRouter()

# 仅当 JVLANG_AGENT_TOKEN 显式设置时才启用 fallback；空值表示禁用所有硬编码 token。
HARDCODED_TOKEN = os.environ.get("JVLANG_AGENT_TOKEN", "").strip() or None

# Agent 最新版本号 — 读仓库根 VERSION 文件
_VERSION_PATH = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "VERSION")
)

_MODULE_RELEASE_PATH = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "MODULE_RELEASE.json")
)
_MODULE_RELEASE_BETA_PATH = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "MODULE_RELEASE_BETA.json")
)

def _read_module_release(channel: str) -> dict:
    """读取模块发布元数据。channel='beta' 读 BETA 文件，否则读正式文件。"""
    path = _MODULE_RELEASE_BETA_PATH if channel == "beta" else _MODULE_RELEASE_PATH
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        logger.debug("Module release file not found: %s", path)
        return {}
    except (json.JSONDecodeError, PermissionError, OSError) as e:
        logger.warning("Failed to read module release file %s: %s", path, e)
        return {}


@router.get("/version")
async def agent_version(channel: str = "stable"):
    """返回当前 agent 最新版本号、下载地址、和热加载模块信息。

    channel=stable（默认）: 生产版本
    channel=beta: 测试版本
    """
    # EXE 版本：仅当 EXE 实际重建并上传 OSS 后才更新
    # 优先读 EXE_VERSION，不存在时回退到 VERSION（兼容旧部署）
    version = "0.0.0"
    exe_version_path = os.path.join(os.path.dirname(_VERSION_PATH), "EXE_VERSION")
    if os.path.exists(exe_version_path):
        version_path = exe_version_path
    else:
        version_path = _VERSION_PATH
    if channel == "beta":
        beta_path = os.path.join(os.path.dirname(_VERSION_PATH), "EXE_VERSION_BETA")
        if os.path.exists(beta_path):
            version_path = beta_path
    try:
        with open(version_path, "r", encoding="utf-8") as f:
            version = f.read().strip()
    except Exception:
        logger.exception("Failed to read EXE_VERSION file")

    download_url_env = "AGENT_DOWNLOAD_URL"
    if channel == "beta":
        download_url_env = "AGENT_BETA_DOWNLOAD_URL"
    download_url = os.getenv(
        download_url_env,
        "https://jvlangai-downloads.oss-cn-hangzhou.aliyuncs.com/jvlang-agent.exe",
    )

    # 热加载模块信息（可选字段，老 EXE 忽略）
    module_info = _read_module_release(channel)
    return {
        "version": version,
        "download_url": download_url,
        **{k: v for k, v in module_info.items() if v != ""},
    }


async def _resolve_agent(token: str) -> tuple[str | None, int | None]:
    """
    返回 (agent_id, user_id)；无效 token 返回 (None, None)。
    标准路径：DB 查 DevicePair。
    可选 fallback：仅当显式设置 JVLANG_AGENT_TOKEN 环境变量时，匹配该 token → agent_id="default"。
    """
    if not token:
        return None, None

    try:
        from jvlang.database import async_session
        from jvlang.models import DevicePair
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

    if HARDCODED_TOKEN and token == HARDCODED_TOKEN:
        return "default", None

    return None, None


@router.get("/status")
async def agent_status(user: User = Depends(get_current_user)):
    """前端轮询：当前用户名下已连接的 agent 数量。"""
    user_agent_ids = [
        agent_id for agent_id, conn in agent_registry._agents.items()
        if conn.user_id == user.id
    ]
    return JSONResponse({
        "connected": len(user_agent_ids) > 0,
        "count": len(user_agent_ids),
        "agent_ids": user_agent_ids,
    })


def _resolve_user_id_from_query_token(token: str) -> int | None:
    """SSE 不支持自定义 header，只能从查询参数取 access_token。"""
    if not token:
        return None
    payload = _verify_token(token)
    if not payload or payload.get("type") != "access":
        return None
    try:
        return int(payload["sub"])
    except (KeyError, ValueError, TypeError):
        return None


@router.get("/events")
async def agent_events(request: Request, token: str = ""):
    """SSE：前端订阅 agent 推送的任务进度事件。

    EventSource 不支持自定义 header，所以 token 从查询参数传：
        new EventSource('/api/jvlang/agent/events?token=' + accessToken)
    """
    user_id = _resolve_user_id_from_query_token(token)
    if user_id is None:
        raise HTTPException(401, "缺少或无效的 access_token")

    from jvlang.agent_registry import subscribe_events, unsubscribe_events

    async def stream():
        q = subscribe_events(user_id)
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
    from jvlang.services.agent_login_reconcile import schedule_agent_login_reconcile
    schedule_agent_login_reconcile(conn)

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
