"""
平台管理路由。
- list_platforms: 如果 agent 已连接，从 agent 获取真实登录状态；否则全部显示离线。
- trigger_login:  委派给 agent 执行登录（fire-and-forget），立即返回前端。
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from jvlang.agent_registry import agent_registry, AgentNotConnected
from jvlang.database import get_db
from jvlang.models import Platform, User
from jvlang.routers.auth import get_current_user
from jvlang.services.app_config_service import enabled_platform_map
from jvlang.services.capability_service import get_effective_config, require_feature, require_platform
from jvlang.services.tenant_service import get_or_create_default_tenant

logger = logging.getLogger("jvlang.platforms")
router = APIRouter(dependencies=[Depends(get_current_user)])

HIDDEN_STATUS_CAPABILITIES = {"content_monitor", "content_publish"}


class PlatformOut(BaseModel):
    id: int
    name: str
    code: str
    login_active: bool
    login_verified: bool = False  # 是否通过浏览器验证
    last_login: Optional[datetime]

    model_config = {"from_attributes": True}


@router.get("", response_model=list[PlatformOut])
async def list_platforms(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    verify: bool = False,  # ?verify=true 启用浏览器验证
    codes: str = Query("", description="Comma-separated platform codes to return/verify"),
    include_hidden: bool = Query(False, description="Allow tenant owners/admins to include hidden platforms"),
):
    await require_feature(db, user, "platform_login")
    from collections import defaultdict
    from jvlang.models import ShopAccount
    from jvlang.services.login_state_service import (
        state_platform_for_capability,
        supported_capabilities,
    )

    result = await db.execute(select(Platform))
    platforms = result.scalars().all()
    config = await get_effective_config(db, user)
    requested_codes = {c.strip() for c in codes.split(",") if c.strip()}
    enabled_platforms = enabled_platform_map(config)
    include_all_hidden = False
    if include_hidden:
        _tenant, member = await get_or_create_default_tenant(db, user)
        include_all_hidden = user.role == "admin" or member.role == "owner"
        if not include_all_hidden and not requested_codes:
            raise HTTPException(403, "Tenant owner permission required")
    visible_codes = {
        code
        for code, item in enabled_platforms.items()
        if (
            item.get("visible", True)
            or include_all_hidden
            or (
                include_hidden
                and code in requested_codes
                and HIDDEN_STATUS_CAPABILITIES.intersection(set(item.get("capabilities", [])))
            )
        )
    }
    platforms = [p for p in platforms if p.code in visible_codes]
    if requested_codes:
        platforms = [p for p in platforms if p.code in requested_codes]
    if not platforms:
        return []

    # 查该用户的 ShopAccount
    acct_result = await db.execute(
        select(ShopAccount).where(ShopAccount.user_id == user.id)
    )
    accounts = acct_result.scalars().all()
    account_names_by_platform: dict[str, list[str]] = defaultdict(list)
    for a in accounts:
        for capability in supported_capabilities(a.platform_code):
            account_names_by_platform[
                state_platform_for_capability(a.platform_code, capability)
            ].append(a.account_name)

    # 向 agent 查登录状态
    status_map: dict[str, bool] = {}
    verified_map: dict[str, bool] = {}
    try:
        conn = agent_registry.get_any_for_user(user.id)
        rpc_params = {"verify": verify}
        if requested_codes:
            rpc_params["platforms"] = sorted({p.code for p in platforms})
        if account_names_by_platform:
            rpc_params["account_names"] = dict(account_names_by_platform)
        raw = await conn.call("get_login_status", rpc_params, timeout=120.0 if verify else 5.0)

        platform_codes = {p.code for p in platforms}
        for key, active in raw.items():
            if not active:
                continue
            if key in platform_codes:
                status_map[key] = True
                continue
            for platform_code in sorted(platform_codes, key=len, reverse=True):
                if key.startswith(f"{platform_code}_"):
                    status_map[platform_code] = True
                    break
        # 浏览器验证过的标记
        if verify:
            verified_map = {k: v for k, v in raw.items()}
    except AgentNotConnected:
        pass
    except Exception:
        logger.warning("get_login_status from agent failed, showing all offline")

    for p in platforms:
        p.login_active = bool(status_map.get(p.code, False))
        p.login_verified = bool(verified_map.get(p.code, False)) if verify else False

    return platforms


@router.post("/{code}/login")
async def trigger_login(code: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await require_feature(db, user, "platform_login")
    await require_platform(db, user, code, "login")
    result = await db.execute(select(Platform).where(Platform.code == code))
    platform = result.scalars().first()
    if not platform:
        raise HTTPException(404, "平台不存在")

    try:
        conn = agent_registry.get_any_for_user(user.id)
    except AgentNotConnected:
        raise HTTPException(503, "本地代理未连接，请先下载并运行 jvlang-agent.exe")

    # fire-and-forget：启动登录协程但不等待完成（登录需要用户扫码，可能等 120s）
    async def _do_login():
        try:
            await conn.call("login", {"platform": code}, timeout=180.0)
            platform.last_login = datetime.now()
            await db.commit()
        except Exception:
            logger.exception("agent login failed for platform=%s", code)

    asyncio.create_task(_do_login())

    return {"message": f"{platform.name} 登录已启动，请在弹出的浏览器中完成扫码"}


@router.post("/{code}/logout")
async def trigger_logout(code: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await require_feature(db, user, "platform_login")
    await require_platform(db, user, code, "login")
    result = await db.execute(select(Platform).where(Platform.code == code))
    platform = result.scalars().first()
    if not platform:
        raise HTTPException(404, "平台不存在")

    try:
        conn = agent_registry.get_any_for_user(user.id)
        r = await conn.call("logout", {"platform": code}, timeout=10.0)
        if r.get("ok"):
            return {"message": f"已退出 {platform.name} 登录"}
        else:
            raise HTTPException(500, r.get("error", "退出登录失败"))
    except AgentNotConnected:
        raise HTTPException(503, "本地代理未连接")
