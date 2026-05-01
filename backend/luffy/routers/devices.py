"""
设备配对路由。

流程：
  1. 本地 agent 启动 → POST /devices/register {code, agent_id, machine_name}
  2. 用户在前端输入 6 位码 → POST /devices/claim {code}  → 返回 agent_token
  3. agent 每 3s 轮询 GET /devices/pair-status?code=xxx
     → 拿到 agent_token 后存本地、断开旧连接、用新 token 重连 WS
"""
from __future__ import annotations

import secrets
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from luffy.database import get_db
from luffy.limiter import limiter
from luffy.models import DevicePair, User
from luffy.routers.auth import get_current_user

router = APIRouter()


class RegisterRequest(BaseModel):
    code: str
    agent_id: str
    machine_name: str = ""


class ClaimRequest(BaseModel):
    code: str


class DeviceOut(BaseModel):
    agent_id: str
    machine_name: str
    bound: bool
    bound_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


@router.post("/register", status_code=201)
@limiter.limit("10/minute")
async def register_device(request: Request, body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    """Agent 调用：登记配对码，等待用户 claim。"""
    # 同一 agent_id 再次注册：更新 code（重启时重新配对）
    result = await db.execute(select(DevicePair).where(DevicePair.agent_id == body.agent_id))
    pair = result.scalars().first()
    if pair:
        pair.code = body.code
        pair.machine_name = body.machine_name
        pair.bound = False
        pair.agent_token = None
        pair.bound_at = None
    else:
        pair = DevicePair(
            code=body.code,
            agent_id=body.agent_id,
            machine_name=body.machine_name,
        )
        db.add(pair)
    await db.commit()
    return {"ok": True}


@router.post("/claim")
async def claim_device(body: ClaimRequest, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """用户在前端输入码，认领设备，签发长期 token。"""
    result = await db.execute(select(DevicePair).where(DevicePair.code == body.code))
    pair = result.scalars().first()
    if not pair:
        raise HTTPException(404, "配对码不存在或已过期")
    if pair.bound:
        raise HTTPException(400, "此设备已被认领")

    pair.agent_token = secrets.token_hex(24)
    pair.bound = True
    pair.bound_at = datetime.now()
    pair.user_id = user.id
    await db.commit()
    return {"ok": True, "agent_id": pair.agent_id, "machine_name": pair.machine_name}


@router.get("/pair-status")
@limiter.limit("30/minute")
async def pair_status(request: Request, code: str, db: AsyncSession = Depends(get_db)):
    """Agent 轮询：是否已被用户 claim，以及获取 agent_token。"""
    result = await db.execute(select(DevicePair).where(DevicePair.code == code))
    pair = result.scalars().first()
    if not pair:
        raise HTTPException(404, "code not found")
    return {
        "bound": pair.bound,
        "agent_token": pair.agent_token if pair.bound else None,
        "agent_id": pair.agent_id,
    }


@router.get("", response_model=list[DeviceOut])
async def list_devices(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(
        select(DevicePair).where(DevicePair.bound == True, DevicePair.user_id == user.id)
    )
    return result.scalars().all()


@router.delete("/{agent_id}")
async def delete_device(agent_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """前端：解绑设备。"""
    result = await db.execute(select(DevicePair).where(DevicePair.agent_id == agent_id, DevicePair.user_id == user.id))
    pair = result.scalars().first()
    if not pair:
        raise HTTPException(404, "设备不存在")
    await db.delete(pair)
    await db.commit()
    return {"message": "已解绑"}
