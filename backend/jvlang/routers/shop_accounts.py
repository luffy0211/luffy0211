from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field
from jvlang.database import async_session, get_db
from jvlang.models import LoginSession, LoginState, ShopAccount, User
from jvlang.routers.auth import get_current_user
from jvlang.services.app_config_service import enabled_platform_map
from jvlang.services.capability_service import get_effective_config, require_feature, require_platform
from jvlang.services.login_state_service import (
    ALL_CAPABILITIES,
    capability_labels,
    canonical_shop_platform,
    create_login_session,
    default_capability,
    is_supported_capability,
    scope_for_capability,
    state_key,
    state_platform_for_capability,
    supported_capabilities,
    update_login_session,
    upsert_login_state,
)

router = APIRouter(dependencies=[Depends(get_current_user)])


class ShopAccountOut(BaseModel):
    id: int
    platform_code: str
    account_name: str
    external_shop_id: str = ""
    external_shop_name: str = ""
    identity_fingerprint: str = ""
    status: str = "active"
    login_active: bool = False
    login_status: str = "unknown"
    login_capabilities: dict[str, bool] = Field(default_factory=dict)
    supported_capabilities: list[str] = Field(default_factory=list)
    capability_labels: dict[str, str] = Field(default_factory=dict)
    last_error: str = ""
    last_login: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ShopAccountCreate(BaseModel):
    platform_code: str = Field(default="doudian", max_length=50)
    account_name: str = Field(max_length=100)


def _platform_filter_codes(platform_code: str) -> list[str]:
    if platform_code in {"xhs", "xhs_note", "xiaohongshu"}:
        return ["xhs", "xhs_note", "xiaohongshu"]
    return [platform_code] if platform_code else []


async def _require_shop_accounts_feature(db: AsyncSession, user: User) -> None:
    await require_feature(db, user, "shop_accounts")


async def _require_account_platform(db: AsyncSession, user: User, platform_code: str) -> str:
    code = canonical_shop_platform((platform_code or "").strip())
    await require_platform(db, user, code, "login")
    return code


ACCOUNT_CAPABILITY_REQUIREMENTS = {
    "listing": "listing",
    "after_sale": "after_sale",
    "content": "content_publish",
    "collect": "collect",
}


async def _require_account_login_capability(
    db: AsyncSession,
    user: User,
    platform_code: str,
    capability: str,
) -> None:
    code = await _require_account_platform(db, user, platform_code)
    required_capability = ACCOUNT_CAPABILITY_REQUIREMENTS.get(capability)
    if required_capability:
        await require_platform(db, user, code, required_capability)


async def _allowed_account_platforms(db: AsyncSession, user: User) -> set[str]:
    config = await get_effective_config(db, user)
    return {
        canonical_shop_platform(code)
        for code, item in enabled_platform_map(config).items()
        if "login" in set(item.get("capabilities", []))
    }


def _account_out(
    account: ShopAccount,
    *,
    login_active: bool = False,
    login_status: str = "unknown",
    login_capabilities: dict[str, bool] | None = None,
    last_login: datetime | None = None,
    last_error: str = "",
) -> ShopAccountOut:
    return ShopAccountOut(
        id=account.id,
        platform_code=canonical_shop_platform(account.platform_code),
        account_name=account.account_name,
        external_shop_id=account.external_shop_id or "",
        external_shop_name=account.external_shop_name or "",
        identity_fingerprint=account.identity_fingerprint or "",
        status=account.status or "active",
        login_active=login_active,
        login_status=login_status,
        login_capabilities=login_capabilities or {},
        supported_capabilities=list(supported_capabilities(account.platform_code)),
        capability_labels=capability_labels(account.platform_code),
        last_login=last_login,
        last_error=last_error,
        created_at=account.created_at,
    )


@router.get("", response_model=list[ShopAccountOut])
async def list_accounts(
    platform_code: str = Query(""),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_shop_accounts_feature(db, user)
    allowed_platforms = await _allowed_account_platforms(db, user)
    if platform_code:
        await _require_account_platform(db, user, platform_code)

    query = select(ShopAccount).where(ShopAccount.user_id == user.id)
    if platform_code:
        query = query.where(ShopAccount.platform_code.in_(_platform_filter_codes(platform_code)))
    result = await db.execute(query.order_by(ShopAccount.created_at.desc()))
    accounts = [
        account
        for account in result.scalars().all()
        if canonical_shop_platform(account.platform_code) in allowed_platforms
    ]

    # 收集已有的 DB 账号名（用于去重）
    db_keys: set[str] = set()
    for a in accounts:
        canonical = canonical_shop_platform(a.platform_code)
        db_keys.add(f"{a.platform_code}_{a.account_name}")
        db_keys.add(f"{canonical}_{a.account_name}")
        if canonical == "xhs":
            db_keys.add(f"xhs_note_{a.account_name}")
            db_keys.add(f"xiaohongshu_{a.account_name}")

    # 查询 agent 获取登录状态 + 发现 state 文件中的账号
    login_status: dict[str, bool] = {}
    discovered: dict[str, list[str]] = {}
    try:
        from jvlang.agent_registry import agent_registry
        conn = agent_registry.get_any_for_user(user.id) if user.id else agent_registry.get_any()
        verify_live = bool(platform_code and canonical_shop_platform(platform_code) == "xhs")
        account_names_by_platform: dict[str, list[str]] = {}
        for a in accounts:
            for capability in supported_capabilities(a.platform_code):
                state_platform = state_platform_for_capability(a.platform_code, capability)
                account_names_by_platform.setdefault(state_platform, []).append(a.account_name)
        rpc_params = {"account_names": account_names_by_platform, "discover": True}
        if verify_live:
            rpc_params["verify"] = True
            rpc_params["platforms"] = ["xhs", "xhs_note"]
            rpc_params["verify_platforms"] = False
        result_rpc = await agent_registry.call(
            conn.agent_id,
            "get_login_status",
            rpc_params,
            timeout=45.0 if verify_live else 5.0,
        )
        if isinstance(result_rpc, dict):
            discovered = result_rpc.pop("_discovered", {})
            login_status = {k: bool(v) for k, v in result_rpc.items()}
    except Exception:
        verify_live = False
        pass

    state_rows = {}
    if accounts:
        state_result = await db.execute(
            select(LoginState).where(
                LoginState.user_id == user.id,
                LoginState.shop_account_id.in_([a.id for a in accounts]),
            )
        )
        for row in state_result.scalars().all():
            state_rows[(row.shop_account_id, row.capability)] = row

    latest_sessions = {}
    if accounts:
        session_result = await db.execute(
            select(LoginSession).where(
                LoginSession.user_id == user.id,
                LoginSession.shop_account_id.in_([a.id for a in accounts]),
            ).order_by(LoginSession.updated_at.desc())
        )
        for row in session_result.scalars().all():
            latest_sessions.setdefault(row.shop_account_id, row)

    out = []
    # DB 中的账号
    for a in accounts:
        canonical = canonical_shop_platform(a.platform_code)
        capabilities = {}
        for capability in supported_capabilities(canonical):
            state_platform = state_platform_for_capability(canonical, capability)
            state_key_name = f"{state_platform}_{a.account_name}"
            capabilities[capability] = bool(login_status.get(state_key_name, False))

        if not verify_live:
            for capability, state in state_rows.items():
                state_account_id, state_capability = capability
                if state_account_id == a.id and state.login_status == "active":
                    capabilities[state_capability] = True

        latest_session = latest_sessions.get(a.id)
        last_state = state_rows.get((a.id, "listing")) or state_rows.get((a.id, "content"))
        login_active = any(capabilities.values())
        login_status_value = "active" if login_active else (
            latest_session.status if latest_session and latest_session.status not in {"success"} else "unknown"
        )
        out.append(_account_out(
            a,
            login_active=login_active,
            login_status=login_status_value,
            login_capabilities=capabilities,
            last_login=last_state.last_login_at if last_state else None,
            last_error="" if login_active else (
                (latest_session.error_msg if latest_session else "") or (last_state.last_error if last_state else "")
            ),
        ))

    # state 文件中发现但 DB 中没有的账号（虚拟账号，id=0）
    from datetime import datetime as _dt
    now = _dt.now()
    filter_codes = set(_platform_filter_codes(platform_code)) if platform_code else set()
    for code, names in discovered.items():
        if filter_codes and code not in filter_codes:
            continue
        canonical_code = canonical_shop_platform(code)
        if canonical_code not in allowed_platforms:
            continue
        for name in names:
            key = f"{code}_{name}"
            if key in db_keys:
                continue
            legacy_active = bool(login_status.get(key, False if verify_live else True))
            out.append(ShopAccountOut(
                id=0,
                platform_code=canonical_shop_platform(code),
                account_name=name,
                login_active=legacy_active,
                login_status="legacy_state",
                login_capabilities={default_capability(code): legacy_active},
                supported_capabilities=list(supported_capabilities(code)),
                capability_labels=capability_labels(code),
                created_at=now,
            ))

    return out


@router.post("", response_model=ShopAccountOut)
async def create_account(
    body: ShopAccountCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_shop_accounts_feature(db, user)
    platform_code = canonical_shop_platform(body.platform_code.strip())
    await _require_account_platform(db, user, platform_code)
    account_name = body.account_name.strip()
    if not account_name:
        raise HTTPException(400, "请输入店铺名称")
    existing = await db.execute(
        select(ShopAccount).where(
            ShopAccount.user_id == user.id,
            ShopAccount.platform_code == platform_code,
            ShopAccount.account_name == account_name,
        )
    )
    if existing.scalars().first():
        raise HTTPException(400, "该平台下已存在同名的店铺账号")

    account = ShopAccount(
        user_id=user.id,
        platform_code=platform_code,
        account_name=account_name,
    )
    db.add(account)
    await db.commit()
    await db.refresh(account)
    return _account_out(account)


@router.delete("/{account_id}")
async def delete_account(
    account_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_shop_accounts_feature(db, user)
    account = await db.get(ShopAccount, account_id)
    if not account or account.user_id != user.id:
        raise HTTPException(404, "账号不存在")

    # 通知 agent 删除对应 state 文件
    await _require_account_platform(db, user, account.platform_code)
    state_cleaned = False
    try:
        from jvlang.agent_registry import agent_registry, AgentNotConnected
        conn = agent_registry.get_any_for_user(user.id) if user.id else agent_registry.get_any()
        for capability in supported_capabilities(account.platform_code):
            await agent_registry.call(
                conn.agent_id,
                "logout",
                {
                    "platform": state_platform_for_capability(account.platform_code, capability),
                    "account_name": account.account_name,
                },
                timeout=5.0,
            )
        state_cleaned = True
    except AgentNotConnected:
        pass  # agent 不在线，state 文件之后手动清理
    except Exception:
        pass  # 其他错误也不阻塞删除

    states = await db.execute(
        select(LoginState).where(
            LoginState.user_id == user.id,
            LoginState.shop_account_id == account.id,
        )
    )
    for row in states.scalars().all():
        await db.delete(row)
    sessions = await db.execute(
        select(LoginSession).where(
            LoginSession.user_id == user.id,
            LoginSession.shop_account_id == account.id,
        )
    )
    for row in sessions.scalars().all():
        await db.delete(row)
    await db.delete(account)
    await db.commit()
    return {"message": "已删除" + ("" if state_cleaned else "，agent 离线，登录态文件需在 agent 电脑上手动清理")}


@router.delete("/by-name/{platform_code}/{account_name}")
async def delete_virtual_account(
    platform_code: str,
    account_name: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """删除虚拟账号（state 文件发现的无 DB 记录的账号）"""
    await _require_shop_accounts_feature(db, user)
    await _require_account_platform(db, user, platform_code)
    from jvlang.agent_registry import agent_registry, AgentNotConnected
    try:
        conn = agent_registry.get_any_for_user(user.id) if user.id else agent_registry.get_any()
        await agent_registry.call(
            conn.agent_id, "logout",
            {"platform": platform_code, "account_name": account_name},
            timeout=5.0,
        )
        return {"message": f"已删除 {platform_code}/{account_name} 的 state 文件"}
    except AgentNotConnected:
        raise HTTPException(503, "Agent 未连接，请在 Agent 电脑上手动删除 state 文件")
    except Exception as e:
        raise HTTPException(500, str(e)[:200])


@router.post("/{account_id}/login")
async def login_account(
    account_id: int,
    capability: str = Query(""),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_shop_accounts_feature(db, user)
    account = await db.get(ShopAccount, account_id)
    if not account or account.user_id != user.id:
        raise HTTPException(404, "账号不存在")

    capability = (capability or default_capability(account.platform_code)).strip()
    if capability not in ALL_CAPABILITIES:
        raise HTTPException(400, "不支持的登录能力")
    if not is_supported_capability(account.platform_code, capability):
        raise HTTPException(400, "该平台不支持此登录能力")
    await _require_account_login_capability(db, user, account.platform_code, capability)
    login_platform = state_platform_for_capability(account.platform_code, capability)
    scope = scope_for_capability(capability)
    from jvlang.agent_registry import agent_registry

    conn = agent_registry.get_any_for_user(user.id) if user.id else agent_registry.get_any()
    account_id_value = account.id
    account_name_value = account.account_name
    platform_code_value = account.platform_code
    user_id_value = user.id
    agent_id_value = conn.agent_id
    session = await create_login_session(
        db,
        user_id=user_id_value,
        shop_account_id=account_id_value,
        platform_code=platform_code_value,
        capability=capability,
        scope=scope,
        agent_id=agent_id_value,
        status="starting",
        message="登录已启动",
    )

    async def _fire_and_forget():
        async with async_session() as bg_db:
            await update_login_session(bg_db, session.id, status="waiting_scan", message="等待扫码或登录确认")
        try:
            result = await agent_registry.call(
                agent_id_value, "login",
                {
                    "platform": login_platform,
                    "account_name": account_name_value,
                    "shop_account_id": account_id_value,
                    "capability": capability,
                    "scope": scope,
                },
                timeout=180.0,
            )
            if not result or not result.get("ok", False):
                async with async_session() as bg_db:
                    await update_login_session(
                        bg_db,
                        session.id,
                        status="failed",
                        error_msg=str((result or {}).get("error", "登录失败"))[:500],
                    )
                return
            async with async_session() as bg_db:
                await update_login_session(
                    bg_db,
                    session.id,
                    status="verifying",
                    message="正在校验店铺身份",
                )
                identity = result.get("identity") or {}
                external_shop_id = str(identity.get("external_shop_id") or identity.get("shop_id") or "").strip()
                external_shop_name = str(identity.get("external_shop_name") or identity.get("shop_name") or "").strip()
                fingerprint = str(identity.get("fingerprint") or external_shop_id or "").strip()
                if fingerprint or external_shop_id:
                    duplicate_query = select(ShopAccount).where(
                        ShopAccount.user_id == user_id_value,
                        ShopAccount.platform_code == canonical_shop_platform(platform_code_value),
                        ShopAccount.id != account_id_value,
                    )
                    if external_shop_id:
                        duplicate_query = duplicate_query.where(ShopAccount.external_shop_id == external_shop_id)
                    else:
                        duplicate_query = duplicate_query.where(ShopAccount.identity_fingerprint == fingerprint)
                    duplicate = (await bg_db.execute(duplicate_query.limit(1))).scalar_one_or_none()
                    if duplicate:
                        await update_login_session(
                            bg_db,
                            session.id,
                            status="duplicate",
                            error_msg=f"检测到重复店铺：{duplicate.account_name}",
                            identity=identity,
                        )
                        return
                fresh_account = await bg_db.get(ShopAccount, account_id_value)
                if fresh_account and identity:
                    if external_shop_id:
                        fresh_account.external_shop_id = external_shop_id
                    if external_shop_name:
                        fresh_account.external_shop_name = external_shop_name
                    if fingerprint:
                        fresh_account.identity_fingerprint = fingerprint
                    fresh_account.updated_at = datetime.now()
                await update_login_session(
                    bg_db,
                    session.id,
                    status="saving",
                    message="正在保存登录态",
                    identity=identity,
                )
                await upsert_login_state(
                    bg_db,
                    user_id=user_id_value,
                    shop_account_id=account_id_value,
                    platform_code=platform_code_value,
                    capability=capability,
                    scope=scope,
                    agent_id=agent_id_value,
                    state_key_value=result.get("state_key") or state_key(platform_code_value, account_name_value, capability),
                    state_path_hint=result.get("state_path", ""),
                    login_status="active",
                    identity=identity,
                )
                await update_login_session(
                    bg_db,
                    session.id,
                    status="success",
                    message="登录成功",
                    identity=identity,
                )
                await bg_db.commit()
        except Exception:
            async with async_session() as bg_db:
                await update_login_session(
                    bg_db,
                    session.id,
                    status="failed",
                    error_msg="登录失败，请查看 Agent 日志",
                )

    import asyncio
    asyncio.create_task(_fire_and_forget())
    return {"message": "登录已触发，请在 agent 所在电脑上扫码", "session_id": session.id}


@router.post("/{account_id}/logout")
async def logout_account(
    account_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _require_shop_accounts_feature(db, user)
    account = await db.get(ShopAccount, account_id)
    if not account or account.user_id != user.id:
        raise HTTPException(404, "账号不存在")

    await _require_account_platform(db, user, account.platform_code)
    from jvlang.agent_registry import agent_registry, AgentNotConnected

    try:
        conn = agent_registry.get_any_for_user(user.id) if user.id else agent_registry.get_any()
        for capability in supported_capabilities(account.platform_code):
            await agent_registry.call(
                conn.agent_id,
                "logout",
                {
                    "platform": state_platform_for_capability(account.platform_code, capability),
                    "account_name": account.account_name,
                },
                timeout=5.0,
            )
    except AgentNotConnected:
        pass  # agent 不在线，state 文件保留，之后手动清理
    except Exception:
        pass

    states = await db.execute(
        select(LoginState).where(
            LoginState.user_id == user.id,
            LoginState.shop_account_id == account.id,
        )
    )
    now = datetime.now()
    for row in states.scalars().all():
        row.login_status = "logged_out"
        row.updated_at = now
    await db.commit()

    return {"message": "已退出登录"}
