"""Login state metadata helpers.

Browser cookies remain on the Agent machine. The server only stores routing and
diagnostic metadata so tasks can resolve "shop + capability" without relying on
free-form account_name strings.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


SHOP_CAPABILITIES = {"listing", "after_sale", "content"}
COLLECTOR_CAPABILITY = "collect"
XHS_ALIASES = {"xhs", "xhs_note", "xiaohongshu"}


def canonical_shop_platform(platform_code: str) -> str:
    """Return the business shop platform. xhs_note is a capability, not a shop."""
    return "xhs" if platform_code in XHS_ALIASES else platform_code


def state_platform_for_capability(platform_code: str, capability: str) -> str:
    """Return the legacy state-file platform used by Agent modules."""
    canonical = canonical_shop_platform(platform_code)
    if canonical == "xhs" and capability == "content":
        return "xhs_note"
    return canonical


def default_capability(platform_code: str, task_kind: str = "") -> str:
    if task_kind == "collect":
        return COLLECTOR_CAPABILITY
    if task_kind == "after_sale":
        return "after_sale"
    if task_kind == "content":
        return "content"
    return "listing"


def state_key(platform_code: str, account_name: str | None, capability: str) -> str:
    platform = state_platform_for_capability(platform_code, capability)
    if account_name:
        return f"{platform}:{account_name}"
    return f"{platform}:collector" if capability == COLLECTOR_CAPABILITY else f"{platform}:default"


async def find_login_state(
    db: AsyncSession,
    *,
    user_id: int,
    platform_code: str,
    capability: str,
    shop_account_id: int | None = None,
    agent_id: str = "",
):
    from jvlang.models import LoginState

    query = select(LoginState).where(
        LoginState.user_id == user_id,
        LoginState.platform_code == canonical_shop_platform(platform_code),
        LoginState.capability == capability,
    )
    if shop_account_id is None:
        query = query.where(LoginState.shop_account_id.is_(None))
    else:
        query = query.where(LoginState.shop_account_id == shop_account_id)
    if agent_id:
        query = query.where(LoginState.agent_id == agent_id)
    result = await db.execute(query.order_by(LoginState.updated_at.desc()))
    return result.scalar_one_or_none()


async def upsert_login_state(
    db: AsyncSession,
    *,
    user_id: int,
    platform_code: str,
    capability: str,
    scope: str,
    agent_id: str,
    state_key_value: str,
    shop_account_id: int | None = None,
    state_path_hint: str = "",
    login_status: str = "active",
    last_error: str = "",
    identity: dict[str, Any] | None = None,
):
    from jvlang.models import LoginState

    canonical_platform = canonical_shop_platform(platform_code)
    result = await db.execute(
        select(LoginState).where(
            LoginState.user_id == user_id,
            LoginState.platform_code == canonical_platform,
            LoginState.capability == capability,
            LoginState.state_key == state_key_value,
        )
    )
    row = result.scalar_one_or_none()
    now = datetime.now()
    if row is None:
        row = LoginState(
            user_id=user_id,
            shop_account_id=shop_account_id,
            platform_code=canonical_platform,
            capability=capability,
            scope=scope,
            agent_id=agent_id,
            state_key=state_key_value,
            created_at=now,
        )
        db.add(row)
    row.shop_account_id = shop_account_id
    row.scope = scope
    row.agent_id = agent_id
    row.state_path_hint = state_path_hint or row.state_path_hint
    row.login_status = login_status
    row.last_error = last_error
    row.updated_at = now
    if login_status == "active":
        row.last_login_at = now
        row.last_verified_at = now
    if identity is not None:
        row.identity_snapshot_json = json.dumps(identity, ensure_ascii=False)
    return row


async def create_login_session(
    db: AsyncSession,
    *,
    user_id: int,
    platform_code: str,
    capability: str,
    scope: str,
    agent_id: str,
    shop_account_id: int | None = None,
    status: str = "starting",
    message: str = "",
):
    from jvlang.models import LoginSession

    now = datetime.now()
    row = LoginSession(
        user_id=user_id,
        shop_account_id=shop_account_id,
        platform_code=canonical_shop_platform(platform_code),
        capability=capability,
        scope=scope,
        agent_id=agent_id,
        status=status,
        message=message,
        started_at=now,
        updated_at=now,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def update_login_session(
    db: AsyncSession,
    session_id: int,
    *,
    status: str,
    message: str = "",
    error_msg: str = "",
    identity: dict[str, Any] | None = None,
):
    from jvlang.models import LoginSession

    row = await db.get(LoginSession, session_id)
    if not row:
        return None
    row.status = status
    row.message = message or row.message
    row.error_msg = error_msg
    row.updated_at = datetime.now()
    if status in {"success", "failed", "duplicate", "mismatch"}:
        row.finished_at = row.updated_at
    if identity is not None:
        row.identity_snapshot_json = json.dumps(identity, ensure_ascii=False)
    await db.commit()
    return row
