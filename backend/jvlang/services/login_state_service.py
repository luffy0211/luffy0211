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
ALL_CAPABILITIES = SHOP_CAPABILITIES | {COLLECTOR_CAPABILITY}
XHS_ALIASES = {"xhs", "xhs_note", "xiaohongshu"}

CAPABILITY_LABELS = {
    "listing": "上架",
    "after_sale": "售后",
    "content": "内容",
    "collect": "采集",
}

PLATFORM_CAPABILITIES = {
    # xhs_note is intentionally not a shop platform. It is the content state
    # surface for an xhs ShopAccount.
    "xhs": ("listing", "content"),
    "doudian": ("after_sale", "listing"),
    "shipinhao": ("listing",),
    "qianniu": ("listing",),
    "pinduoduo": ("listing",),
    "weixin": ("listing",),
    # Collector platforms keep their state separate from shop operations.
    "taobao": ("collect",),
    "3e3e": ("collect",),
}


def canonical_shop_platform(platform_code: str) -> str:
    """Return the business shop platform. xhs_note is a capability, not a shop."""
    return "xhs" if platform_code in XHS_ALIASES else platform_code


def supported_capabilities(platform_code: str) -> tuple[str, ...]:
    canonical = canonical_shop_platform(platform_code)
    return PLATFORM_CAPABILITIES.get(canonical, ("listing",))


def capability_label(capability: str) -> str:
    return CAPABILITY_LABELS.get(capability, capability)


def capability_labels(platform_code: str) -> dict[str, str]:
    return {cap: capability_label(cap) for cap in supported_capabilities(platform_code)}


def is_supported_capability(platform_code: str, capability: str) -> bool:
    return capability in supported_capabilities(platform_code)


def scope_for_capability(capability: str) -> str:
    return "collector" if capability == COLLECTOR_CAPABILITY else "shop"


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
    capabilities = supported_capabilities(platform_code)
    return capabilities[0] if capabilities else "listing"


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
    return result.scalars().first()


async def require_current_agent_login_state(
    db: AsyncSession,
    *,
    user_id: int | None,
    shop_account_id: int | None,
    platform_code: str,
    capability: str,
    agent_id: str,
    allow_legacy: bool = False,
):
    """Require a shop capability state to belong to the selected Agent.

    Missing metadata is rejected by default so the frontend account state and
    task execution use the same source of truth.
    """
    if not user_id:
        raise RuntimeError("任务缺少用户关联，无法校验登录态")
    if not agent_id:
        raise RuntimeError("当前 Agent 未连接，无法校验登录态")
    if not shop_account_id:
        if allow_legacy:
            return None
        raise RuntimeError(
            f"任务缺少店铺账号，请在账号管理重新登录 {platform_code}/{capability}"
        )

    from jvlang.models import ShopAccount

    account = await db.get(ShopAccount, shop_account_id)
    if not account or account.user_id != user_id:
        raise RuntimeError("店铺账号不存在或无权操作，请重新创建任务")
    if (account.status or "active") != "active":
        raise RuntimeError(f"店铺账号已停用，请重新启用或更换账号: {account.account_name}")
    if canonical_shop_platform(account.platform_code) != canonical_shop_platform(platform_code):
        raise RuntimeError(f"店铺账号与平台不匹配，请重新创建任务: {platform_code}")
    if not is_supported_capability(account.platform_code, capability):
        raise RuntimeError(f"店铺账号不支持该能力，请重新登录: {platform_code}/{capability}")

    state = await find_login_state(
        db,
        user_id=user_id,
        platform_code=platform_code,
        capability=capability,
        shop_account_id=shop_account_id,
        agent_id=agent_id,
    )
    if state is None:
        if allow_legacy:
            return None
        raise RuntimeError(
            f"店铺登录态缺少能力元数据，请在账号管理重新登录 {platform_code}/{capability}"
        )
    if state.login_status != "active" or state.agent_id != agent_id:
        raise RuntimeError(
            f"店铺登录态未绑定到当前 Agent，请在账号管理重新登录 {platform_code}/{capability}"
        )
    return state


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
