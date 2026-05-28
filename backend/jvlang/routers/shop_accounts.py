from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field
from jvlang.database import get_db
from jvlang.models import ShopAccount, User
from jvlang.routers.auth import get_current_user

router = APIRouter(dependencies=[Depends(get_current_user)])


class ShopAccountOut(BaseModel):
    id: int
    platform_code: str
    account_name: str
    login_active: bool = False
    last_login: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ShopAccountCreate(BaseModel):
    platform_code: str = Field(default="doudian", max_length=50)
    account_name: str = Field(max_length=100)


@router.get("", response_model=list[ShopAccountOut])
async def list_accounts(
    platform_code: str = Query(""),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(ShopAccount).where(ShopAccount.user_id == user.id)
    if platform_code:
        query = query.where(ShopAccount.platform_code == platform_code)
    result = await db.execute(query.order_by(ShopAccount.created_at.desc()))
    accounts = list(result.scalars().all())

    # 收集已有的 DB 账号名（用于去重）
    db_keys: set[str] = {f"{a.platform_code}_{a.account_name}" for a in accounts}

    # 查询 agent 获取登录状态 + 发现 state 文件中的账号
    login_status: dict[str, bool] = {}
    discovered: dict[str, list[str]] = {}
    try:
        from jvlang.agent_registry import agent_registry
        conn = agent_registry.get_any_for_user(user.id) if user.id else agent_registry.get_any()
        account_names_by_platform: dict[str, list[str]] = {}
        for a in accounts:
            account_names_by_platform.setdefault(a.platform_code, []).append(a.account_name)
        result_rpc = await agent_registry.call(
            conn.agent_id, "get_login_status",
            {"account_names": account_names_by_platform, "discover": True},
            timeout=5.0,
        )
        if isinstance(result_rpc, dict):
            discovered = result_rpc.pop("_discovered", {})
            login_status = {k: bool(v) for k, v in result_rpc.items()}
    except Exception:
        pass

    out = []
    # DB 中的账号
    for a in accounts:
        key = f"{a.platform_code}_{a.account_name}"
        out.append(ShopAccountOut(
            id=a.id,
            platform_code=a.platform_code,
            account_name=a.account_name,
            login_active=login_status.get(key, False),
            created_at=a.created_at,
        ))

    # state 文件中发现但 DB 中没有的账号（虚拟账号，id=0）
    from datetime import datetime as _dt
    now = _dt.now()
    for code, names in discovered.items():
        if platform_code and platform_code != code:
            continue
        for name in names:
            key = f"{code}_{name}"
            if key in db_keys:
                continue
            out.append(ShopAccountOut(
                id=0,
                platform_code=code,
                account_name=name,
                login_active=login_status.get(key, True),
                created_at=now,
            ))

    return out


@router.post("", response_model=ShopAccountOut)
async def create_account(
    body: ShopAccountCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    existing = await db.execute(
        select(ShopAccount).where(
            ShopAccount.user_id == user.id,
            ShopAccount.platform_code == body.platform_code,
            ShopAccount.account_name == body.account_name,
        )
    )
    if existing.scalars().first():
        raise HTTPException(400, "该平台下已存在同名的店铺账号")

    account = ShopAccount(
        user_id=user.id,
        platform_code=body.platform_code,
        account_name=body.account_name,
    )
    db.add(account)
    await db.commit()
    await db.refresh(account)
    return ShopAccountOut(
        id=account.id,
        platform_code=account.platform_code,
        account_name=account.account_name,
        login_active=False,
        created_at=account.created_at,
    )


@router.delete("/{account_id}")
async def delete_account(
    account_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    account = await db.get(ShopAccount, account_id)
    if not account or account.user_id != user.id:
        raise HTTPException(404, "账号不存在")

    # 通知 agent 删除对应 state 文件
    state_cleaned = False
    try:
        from jvlang.agent_registry import agent_registry, AgentNotConnected
        conn = agent_registry.get_any_for_user(user.id) if user.id else agent_registry.get_any()
        await agent_registry.call(
            conn.agent_id, "logout",
            {"platform": account.platform_code, "account_name": account.account_name},
            timeout=5.0,
        )
        state_cleaned = True
    except AgentNotConnected:
        pass  # agent 不在线，state 文件之后手动清理
    except Exception:
        pass  # 其他错误也不阻塞删除

    await db.delete(account)
    await db.commit()
    return {"message": "已删除" + ("" if state_cleaned else "，agent 离线，登录态文件需在 agent 电脑上手动清理")}


@router.delete("/by-name/{platform_code}/{account_name}")
async def delete_virtual_account(
    platform_code: str,
    account_name: str,
    user: User = Depends(get_current_user),
):
    """删除虚拟账号（state 文件发现的无 DB 记录的账号）"""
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
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    account = await db.get(ShopAccount, account_id)
    if not account or account.user_id != user.id:
        raise HTTPException(404, "账号不存在")

    from jvlang.agent_registry import agent_registry

    conn = agent_registry.get_any_for_user(user.id) if user.id else agent_registry.get_any()

    async def _fire_and_forget():
        try:
            await agent_registry.call(
                conn.agent_id, "login",
                {"platform": account.platform_code, "account_name": account.account_name},
                timeout=180.0,
            )
        except Exception:
            pass

    import asyncio
    asyncio.create_task(_fire_and_forget())
    return {"message": "登录已触发，请在 agent 所在电脑上扫码"}


@router.post("/{account_id}/logout")
async def logout_account(
    account_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    account = await db.get(ShopAccount, account_id)
    if not account or account.user_id != user.id:
        raise HTTPException(404, "账号不存在")

    from jvlang.agent_registry import agent_registry, AgentNotConnected

    try:
        conn = agent_registry.get_any_for_user(user.id) if user.id else agent_registry.get_any()
        await agent_registry.call(
            conn.agent_id, "logout",
            {"platform": account.platform_code, "account_name": account.account_name},
            timeout=5.0,
        )
    except AgentNotConnected:
        pass  # agent 不在线，state 文件保留，之后手动清理
    except Exception:
        pass

    return {"message": "已退出登录"}
