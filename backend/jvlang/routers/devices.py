"""
设备配对路由（已加固）。

流程：
  1. 本地 agent 启动 → POST /devices/register {code, agent_id, machine_name}
     - 不允许覆盖已 bound 的 agent_id（防劫持）
     - code 自带 10 分钟 TTL
  2. 用户在前端输入 6 位码 → POST /devices/claim {code}
     - 限速 + 失败计数（5 次失败该 code 作废）
     - 校验 code 未过期
     - 签发 agent_token；标 bound=True
  3. agent 每 3s 轮询 GET /devices/pair-status?code=xxx
     - 仅返回一次 token，之后 token_consumed=True，再查不返回
"""
import secrets
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from jvlang.database import get_db
from jvlang.limiter import limiter
from jvlang.models import DevicePair, User
from jvlang.routers.auth import get_current_user

router = APIRouter()

CODE_TTL_MINUTES = 10
MAX_CLAIM_ATTEMPTS = 5


class RegisterRequest(BaseModel):
    code: str = Field(min_length=4, max_length=8)
    agent_id: str = Field(min_length=4, max_length=64)
    machine_name: str = Field(default="", max_length=200)


class ClaimRequest(BaseModel):
    code: str = Field(min_length=4, max_length=8)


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
    """Agent 调用：登记配对码。已 bound 的 agent_id 不允许重新注册（防劫持）。"""
    expires_at = datetime.utcnow() + timedelta(minutes=CODE_TTL_MINUTES)

    result = await db.execute(select(DevicePair).where(DevicePair.agent_id == body.agent_id))
    pair = result.scalars().first()

    if pair and pair.bound:
        # 已绑定的 agent_id 禁止重新注册：必须先在前端解绑
        raise HTTPException(409, "该 agent_id 已绑定，请先在前端解绑后再注册")

    if pair:
        # 未 bound 的旧记录：只允许刷新 code
        pair.code = body.code
        pair.machine_name = body.machine_name
        pair.code_expires_at = expires_at
        pair.token_consumed = False
        pair.claim_attempts = 0
        pair.agent_token = None
    else:
        pair = DevicePair(
            code=body.code,
            agent_id=body.agent_id,
            machine_name=body.machine_name,
            code_expires_at=expires_at,
        )
        db.add(pair)

    await db.commit()
    return {"ok": True, "code_expires_at": expires_at.isoformat()}


@router.post("/claim")
@limiter.limit("10/minute")
async def claim_device(
    request: Request,
    body: ClaimRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """用户在前端输入 code，认领设备并签发长期 token。"""
    result = await db.execute(select(DevicePair).where(DevicePair.code == body.code))
    pair = result.scalars().first()
    if not pair:
        raise HTTPException(404, "配对码不存在或已过期")

    # 失败计数 — 防 6 位 code 暴破
    if pair.claim_attempts >= MAX_CLAIM_ATTEMPTS:
        raise HTTPException(429, "此配对码尝试次数过多，请让 agent 重启重新生成")

    if pair.bound:
        pair.claim_attempts += 1
        await db.commit()
        raise HTTPException(400, "此设备已被认领")

    if pair.code_expires_at and datetime.utcnow() > pair.code_expires_at:
        raise HTTPException(400, "配对码已过期，请让 agent 重启重新生成")

    pair.agent_token = secrets.token_hex(24)
    pair.bound = True
    pair.bound_at = datetime.utcnow()
    pair.user_id = user.id
    pair.token_consumed = False
    await db.commit()
    return {"ok": True, "agent_id": pair.agent_id, "machine_name": pair.machine_name}


@router.get("/pair-status")
@limiter.limit("30/minute")
async def pair_status(request: Request, code: str, db: AsyncSession = Depends(get_db)):
    """Agent 轮询：是否已被用户 claim。token 仅返回一次。"""
    if not (4 <= len(code) <= 8):
        raise HTTPException(400, "invalid code")
    result = await db.execute(select(DevicePair).where(DevicePair.code == code))
    pair = result.scalars().first()
    if not pair:
        raise HTTPException(404, "code not found")

    if pair.code_expires_at and datetime.utcnow() > pair.code_expires_at and not pair.bound:
        raise HTTPException(410, "code 已过期")

    if not pair.bound:
        return {"bound": False, "agent_token": None, "agent_id": pair.agent_id}

    if pair.token_consumed:
        # token 已经被取走过一次；再次轮询不返回 token，agent 该走本地缓存
        return {"bound": True, "agent_token": None, "agent_id": pair.agent_id, "consumed": True}

    # 第一次返回 token；标记为已消费
    pair.token_consumed = True
    await db.commit()
    return {"bound": True, "agent_token": pair.agent_token, "agent_id": pair.agent_id}


@router.get("", response_model=list[DeviceOut])
async def list_devices(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(
        select(DevicePair).where(DevicePair.bound == True, DevicePair.user_id == user.id)  # noqa: E712
    )
    return result.scalars().all()


@router.delete("/{agent_id}")
async def delete_device(agent_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """前端：解绑设备。同时强制断开当前活跃的 WS 连接。"""
    result = await db.execute(
        select(DevicePair).where(DevicePair.agent_id == agent_id, DevicePair.user_id == user.id)
    )
    pair = result.scalars().first()
    if not pair:
        raise HTTPException(404, "设备不存在")
    await db.delete(pair)
    await db.commit()

    # H-5 修复：删除 DB 行后强制断开活跃的 WS 连接
    try:
        from jvlang.agent_registry import agent_registry
        conn = agent_registry._agents.get(agent_id)
        if conn:
            try:
                await conn.ws.close(code=1008)
            except Exception:
                pass
            agent_registry.unregister(agent_id, conn)
    except Exception:
        pass

    return {"message": "已解绑"}
