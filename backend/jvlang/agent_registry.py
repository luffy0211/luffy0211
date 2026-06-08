"""
本地 Agent 连接注册表 + RPC 调度。

云端 FastAPI 进程内单例,维护 agent_id → 已连接 WebSocket 的映射。
业务路由通过 `agent_registry.call(agent_id, method, params)` 把调用推给本地代理,
本地代理执行 Playwright 后回响应,通过 asyncio.Future 唤醒等待的协程。
"""
from __future__ import annotations

import asyncio
import itertools
import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger("jvlang.agent_registry")
logger.setLevel(logging.INFO)

EXCLUSIVE_RPC_METHODS = {
    "3e3e_selection",
    "after_sale_query",
    "crawl_url",
    "tracking_export",
    "tracking_export_unmarked",
    "upload_batch",
}


class AgentNotConnected(Exception):
    pass


class AgentCallError(Exception):
    pass


class AgentConnection:
    def __init__(self, agent_id: str, ws: WebSocket, user_id: int | None = None) -> None:
        self.agent_id = agent_id
        self.ws = ws
        self.user_id = user_id
        self._pending: dict[int, asyncio.Future] = {}
        self._req_id_iter = itertools.count(1)
        self._send_lock = asyncio.Lock()
        self._exclusive_call_lock = asyncio.Lock()
        # WS 始终在主事件循环里,跨线程调用要 schedule 回这个 loop
        self.loop = asyncio.get_running_loop()

    async def call(self, method: str, params: dict[str, Any], timeout: float = 300.0) -> Any:
        if method in EXCLUSIVE_RPC_METHODS:
            if self._exclusive_call_lock.locked():
                logger.info(
                    "[rpc-queue] method=%s agent=%s waiting for exclusive browser slot",
                    method,
                    self.agent_id,
                )
            async with self._exclusive_call_lock:
                return await self._call_once(method, params, timeout)
        return await self._call_once(method, params, timeout)

    async def _call_once(self, method: str, params: dict[str, Any], timeout: float = 300.0) -> Any:
        req_id = next(self._req_id_iter)
        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        self._pending[req_id] = fut
        logger.info(f"[rpc-call] req_id={req_id} method={method} agent={self.agent_id} timeout={timeout}")

        async with self._send_lock:
            try:
                await self.ws.send_json({"req_id": req_id, "method": method, "params": params})
            except Exception as e:
                self._pending.pop(req_id, None)
                raise AgentCallError(f"agent send failed: {e}") from e

        try:
            return await asyncio.wait_for(fut, timeout=timeout)
        except asyncio.TimeoutError:
            self._pending.pop(req_id, None)
            logger.warning(f"[rpc-timeout] req_id={req_id} method={method} timeout after {timeout}s")
            raise AgentCallError(f"agent call timeout: {method}")
        finally:
            self._pending.pop(req_id, None)

    def dispatch_response(self, payload: dict[str, Any]) -> None:
        """WS recv loop 收到消息时调用。
        - req_id 存在：RPC 响应，唤醒等待的 future
        - kind=event：agent 主动推送的事件，路由给 event_handlers
        """
        kind = payload.get("kind")
        if kind == "event":
            _dispatch_event(self.agent_id, payload)
            return

        req_id = payload.get("req_id")
        if req_id is None:
            logger.warning("agent message missing req_id: %r", payload)
            return
        fut = self._pending.get(req_id)
        if fut is None:
            logger.warning(f"[dispatch] req_id={req_id} 无等待者 (已超时/已断开/已取消), pending_keys={list(self._pending.keys())}")
            return
        if fut.done():
            logger.warning(f"[dispatch] req_id={req_id} future 已完成")
            return
        if "error" in payload:
            logger.info(f"[dispatch] req_id={req_id} 返回错误: {str(payload['error'])[:100]}")
            fut.set_exception(AgentCallError(str(payload["error"])))
        else:
            logger.info(f"[dispatch] req_id={req_id} 返回成功")
            fut.set_result(payload.get("result"))

    def fail_all(self, exc: BaseException) -> None:
        pending_keys = list(self._pending.keys())
        if pending_keys:
            logger.warning(f"[fail_all] agent={self.agent_id} 清理 {len(pending_keys)} 个等待中的 future: {pending_keys}, reason={exc}")
        for fut in list(self._pending.values()):
            if not fut.done():
                fut.set_exception(exc)
        self._pending.clear()


class AgentRegistry:
    def __init__(self) -> None:
        self._agents: dict[str, AgentConnection] = {}

    def register(self, agent_id: str, ws: WebSocket, user_id: int | None = None) -> AgentConnection:
        old = self._agents.get(agent_id)
        if old is not None:
            old.fail_all(AgentCallError("agent reconnected, replacing previous connection"))
        conn = AgentConnection(agent_id, ws, user_id=user_id)
        self._agents[agent_id] = conn
        logger.info("agent connected: %s (user_id=%s)", agent_id, user_id)
        return conn

    def unregister(self, agent_id: str, conn: AgentConnection) -> None:
        cur = self._agents.get(agent_id)
        if cur is conn:
            self._agents.pop(agent_id, None)
            conn.fail_all(AgentCallError("agent disconnected"))
            logger.info("agent disconnected: %s", agent_id)

    def get(self, agent_id: str) -> AgentConnection:
        conn = self._agents.get(agent_id)
        if conn is None:
            raise AgentNotConnected(f"agent {agent_id} not connected")
        return conn

    async def call(
        self,
        agent_id: str,
        method: str,
        params: dict[str, Any] | None = None,
        timeout: float = 300.0,
    ) -> Any:
        conn = self.get(agent_id)
        coro = conn.call(method, params or {}, timeout=timeout)
        # 调用方可能在另一个线程的事件循环里(任务执行器),把协程 schedule 回 WS 所在的 loop
        running = asyncio.get_running_loop()
        if running is conn.loop:
            return await coro
        fut = asyncio.run_coroutine_threadsafe(coro, conn.loop)
        return await asyncio.wrap_future(fut)

    def is_connected(self, agent_id: str) -> bool:
        return agent_id in self._agents

    def any_connected(self) -> bool:
        return len(self._agents) > 0

    def count(self) -> int:
        return len(self._agents)

    def agent_ids(self) -> list[str]:
        return list(self._agents.keys())

    def get_any(self) -> AgentConnection:
        """取任意一个已连接的 agent（无用户隔离，仅向后兼容）"""
        if not self._agents:
            raise AgentNotConnected('no agent connected')
        return next(iter(self._agents.values()))

    def get_any_for_user(self, user_id: int) -> AgentConnection:
        """取该用户任意一个已连接的 agent"""
        for conn in self._agents.values():
            if conn.user_id == user_id:
                return conn
        raise AgentNotConnected(f'no agent connected for user {user_id}')

    def connections_for_user(self, user_id: int) -> list[AgentConnection]:
        return [conn for conn in self._agents.values() if conn.user_id == user_id]


agent_registry = AgentRegistry()

# ── 事件总线 ──────────────────────────────────────────────────────────────────
# agent 主动推 {kind:"event", event:"task_progress", data:{...}}
# 云端订阅者（SSE handler）通过 asyncio.Queue 接收

# 订阅者带 user_id 标记，事件按 agent.user_id 路由 — 防止跨用户事件泄露
_event_queues: list[tuple[asyncio.Queue, int | None]] = []


def subscribe_events(user_id: int | None) -> asyncio.Queue:
    """订阅事件流。user_id=None 仅供内部/管理员使用，路由器层应禁止匿名订阅。"""
    q: asyncio.Queue = asyncio.Queue(maxsize=200)
    _event_queues.append((q, user_id))
    return q


def unsubscribe_events(q: asyncio.Queue) -> None:
    for i, (queue, _uid) in enumerate(list(_event_queues)):
        if queue is q:
            _event_queues.pop(i)
            return


def _dispatch_event(agent_id: str, payload: dict[str, Any]) -> None:
    payload["agent_id"] = agent_id
    # 找出此 agent 属于的 user_id
    conn = agent_registry._agents.get(agent_id)
    agent_user_id = conn.user_id if conn else None
    payload["user_id"] = agent_user_id
    for q, sub_user_id in list(_event_queues):
        if sub_user_id is not None and agent_user_id != sub_user_id:
            continue
        try:
            q.put_nowait(payload)
        except asyncio.QueueFull:
            pass
