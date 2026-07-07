"""Reconcile DB LoginState rows with state files on a connected Agent."""
from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select

from jvlang.database import async_session
from jvlang.models import LoginState, ShopAccount
from jvlang.services.login_state_service import (
    scope_for_capability,
    state_key,
    state_platform_for_capability,
    supported_capabilities,
    upsert_login_state,
)

logger = logging.getLogger("jvlang.agent_login_reconcile")


@dataclass(frozen=True)
class _Candidate:
    account_id: int
    account_name: str
    platform_code: str
    capability: str
    state_platform: str
    state_key: str


def _status_result_key(platform_code: str, account_name: str) -> str:
    return f"{platform_code}_{account_name}"


async def reconcile_agent_login_states(conn, *, verify: bool = False) -> dict[str, Any]:
    """Bind existing local state files to the Agent that just connected.

    The Agent keeps cookies on its own machine; the server only stores routing
    metadata. On reconnect or after re-pairing, this function checks the exact
    account state files on the connected Agent and updates LoginState.agent_id
    when the file is present. If a stale DB row points to a disconnected Agent
    and the current Agent does not have that state file, the row is marked
    missing so tasks ask for a fresh login instead of failing later.
    """
    user_id = getattr(conn, "user_id", None)
    agent_id = getattr(conn, "agent_id", "")
    if not user_id or not agent_id:
        return {"checked": 0, "activated": 0, "missing": 0}

    async with async_session() as db:
        accounts = (
            await db.execute(
                select(ShopAccount).where(
                    ShopAccount.user_id == user_id,
                    ShopAccount.status == "active",
                )
            )
        ).scalars().all()

        candidates: list[_Candidate] = []
        account_names: dict[str, set[str]] = defaultdict(set)
        for account in accounts:
            for capability in supported_capabilities(account.platform_code):
                state_platform = state_platform_for_capability(account.platform_code, capability)
                candidate = _Candidate(
                    account_id=account.id,
                    account_name=account.account_name,
                    platform_code=account.platform_code,
                    capability=capability,
                    state_platform=state_platform,
                    state_key=state_key(account.platform_code, account.account_name, capability),
                )
                candidates.append(candidate)
                account_names[state_platform].add(account.account_name)

        if not candidates:
            return {"checked": 0, "activated": 0, "missing": 0}

        existing_rows = (
            await db.execute(
                select(LoginState).where(
                    LoginState.user_id == user_id,
                    LoginState.shop_account_id.in_([c.account_id for c in candidates]),
                )
            )
        ).scalars().all()
        existing_by_key = {
            (row.platform_code, row.capability, row.state_key): row
            for row in existing_rows
        }

    verify_account_platforms = sorted(
        {
            platform
            for platform in account_names
            if platform in {"3e3e", "xhs"}
        }
    )
    should_verify_accounts = bool(verify or verify_account_platforms)

    rpc_params = {
        "verify": should_verify_accounts,
        "verify_platforms": False,
        "verify_accounts": should_verify_accounts,
        "platforms": sorted(account_names),
        "account_names": {
            platform: sorted(names)
            for platform, names in account_names.items()
        },
    }
    if verify_account_platforms and not verify:
        rpc_params["verify_account_platforms"] = verify_account_platforms

    try:
        status = await conn.call(
            "get_login_status",
            rpc_params,
            timeout=120.0 if should_verify_accounts else 30.0,
        )
    except Exception:
        logger.exception(
            "[login-reconcile] failed to read local login states: user=%s agent=%s",
            user_id,
            agent_id,
        )
        return {"checked": len(candidates), "activated": 0, "missing": 0, "error": "rpc_failed"}

    if not isinstance(status, dict):
        logger.warning("[login-reconcile] unexpected status payload: user=%s agent=%s", user_id, agent_id)
        return {"checked": len(candidates), "activated": 0, "missing": 0, "error": "bad_payload"}

    from jvlang.agent_registry import agent_registry

    connected_agent_ids = {
        c.agent_id
        for c in agent_registry.connections_for_user(user_id)
    }
    now = datetime.now()
    activated = 0
    missing = 0

    async with async_session() as db:
        for candidate in candidates:
            has_state = bool(status.get(_status_result_key(candidate.state_platform, candidate.account_name)))
            key = (candidate.platform_code, candidate.capability, candidate.state_key)
            row = existing_by_key.get(key)
            if has_state:
                await upsert_login_state(
                    db,
                    user_id=user_id,
                    shop_account_id=candidate.account_id,
                    platform_code=candidate.platform_code,
                    capability=candidate.capability,
                    scope=scope_for_capability(candidate.capability),
                    agent_id=agent_id,
                    state_key_value=candidate.state_key,
                    login_status="active",
                    last_error="",
                )
                activated += 1
                continue

            if row is None:
                continue
            if row.login_status != "active":
                continue
            if row.agent_id and row.agent_id in connected_agent_ids and row.agent_id != agent_id:
                continue

            current = await db.get(LoginState, row.id)
            if current is None or current.login_status != "active":
                continue
            current.login_status = "missing"
            current.last_error = "当前已连接 Agent 未找到本账号登录态文件，请重新登录"
            current.updated_at = now
            missing += 1

        await db.commit()

    if activated or missing:
        logger.info(
            "[login-reconcile] user=%s agent=%s checked=%s activated=%s missing=%s",
            user_id,
            agent_id,
            len(candidates),
            activated,
            missing,
        )
    return {"checked": len(candidates), "activated": activated, "missing": missing}


def schedule_agent_login_reconcile(conn) -> None:
    """Start reconciliation without blocking the WebSocket receive loop."""
    import asyncio

    task = asyncio.create_task(reconcile_agent_login_states(conn))

    def _log_done(done_task: asyncio.Task) -> None:
        try:
            done_task.result()
        except asyncio.CancelledError:
            pass
        except Exception:
            logger.exception("[login-reconcile] background task crashed")

    task.add_done_callback(_log_done)
