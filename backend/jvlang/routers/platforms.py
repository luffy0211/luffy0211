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
    result = await db.execute(select(Platform))
    platforms = result.scalars().all()

    # 向 agent 查各平台登录状态；agent 离线时全部显示未登录
    status_map: dict[str, bool] = {}
    try:
        conn = agent_registry.get_any_for_user(user.id)
        status_map = await conn.call("get_login_status", {}, timeout=5.0)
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
