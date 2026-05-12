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

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from jvlang.agent_registry import agent_registry, AgentNotConnected
from jvlang.database import get_db
from jvlang.models import Platform, User
from jvlang.routers.auth import get_current_user

logger = logging.getLogger("jvlang.platforms")
router = APIRouter(dependencies=[Depends(get_current_user)])


class PlatformOut(BaseModel):
    id: int
    name: str
    code: str
    login_active: bool
    last_login: Optional[datetime]

    model_config = {"from_attributes": True}


@router.get("", response_model=list[PlatformOut])
async def list_platforms(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    from collections import defaultdict
    from jvlang.models import ShopAccount

    result = await db.execute(select(Platform))
    platforms = result.scalars().all()

    # 查该用户的 ShopAccount，构建 account_names_by_platform
    acct_result = await db.execute(
        select(ShopAccount).where(ShopAccount.user_id == user.id)
    )
    accounts = acct_result.scalars().all()
    account_names_by_platform: dict[str, list[str]] = defaultdict(list)
    for a in accounts:
        account_names_by_platform[a.platform_code].append(a.account_name)

    # 向 agent 查各账号登录状态，聚合为平台级状态
    status_map: dict[str, bool] = {}
    try:
        conn = agent_registry.get_any_for_user(user.id)
        if account_names_by_platform:
            raw = await conn.call("get_login_status", {"account_names": dict(account_names_by_platform)}, timeout=5.0)
            # raw keys: "doudian_店铺A", "doudian_店铺B", ...
            # aggregate: platform login_active = any account is logged in
            for key, active in raw.items():
                if active:
                    platform_code = key.rsplit("_", 1)[0] if "_" in key else key
                    status_map[platform_code] = True
        else:
            raw = await conn.call("get_login_status", {}, timeout=5.0)
            status_map = raw
    except AgentNotConnected:
        pass
    except Exception:
        logger.warning("get_login_status from agent failed, showing all offline")

    for p in platforms:
        p.login_active = bool(status_map.get(p.code, False))

    return platforms


@router.post("/{code}/login")
async def trigger_login(code: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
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
