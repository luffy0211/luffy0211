"""选品模块 REST API — 3e3e 选品"""
import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from jvlang.database import get_db
from jvlang.models import SelectionTask, User, Product, ShopAccount, LoginState
from jvlang.routers.auth import get_current_user
from jvlang.routers._task_helpers import (
    check_concurrency, list_tasks, get_one, delete_one, cancel_one,
)
from jvlang.schemas.common import BaseTaskOut as TaskOut, TaskListOut
from jvlang.services.capability_service import get_limit, require_feature, require_platform

SelectionTaskListOut = TaskListOut[TaskOut]

router = APIRouter()

MAX_CONCURRENT = 3
_running_tasks: dict[int, asyncio.Task] = {}


class CreateTaskBody(BaseModel):
    max_items: int = 0
    browser_mode: str = "foreground"


async def _require_active_3e3e_collect_login(db: AsyncSession, user: User) -> None:
    result = await db.execute(
        select(LoginState.id)
        .join(ShopAccount, LoginState.shop_account_id == ShopAccount.id)
        .where(
            LoginState.user_id == user.id,
            LoginState.platform_code == "3e3e",
            LoginState.capability == "collect",
            LoginState.login_status == "active",
            LoginState.agent_id != "",
            ShopAccount.user_id == user.id,
            ShopAccount.platform_code == "3e3e",
            ShopAccount.status == "active",
        )
        .limit(1)
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(400, "3e3e 未登录，请先在账号管理中登录采集账号")


@router.post("/tasks", response_model=TaskOut, status_code=201)
async def create_task(
    body: CreateTaskBody = CreateTaskBody(),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await require_feature(db, user, "selection")
    await require_platform(db, user, "3e3e", "collect")
    await _require_active_3e3e_collect_login(db, user)
    max_concurrent = await get_limit(db, user, "selection.max_concurrent", MAX_CONCURRENT)
    await check_concurrency(db, user.id, SelectionTask, max_concurrent)
    task = SelectionTask(user_id=user.id, status="pending")
    db.add(task)
    await db.commit()
    await db.refresh(task)

    from jvlang.services.selection.runner import run_selection
    browser_mode = "hidden" if body.browser_mode == "hidden" else "foreground"
    bg_task = asyncio.create_task(
        run_selection(task.id, max_items=body.max_items, browser_mode=browser_mode)
    )
    _running_tasks[task.id] = bg_task
    bg_task.add_done_callback(lambda _t: _running_tasks.pop(task.id, None))
    return task


@router.post("/tasks/{task_id}/cancel")
async def cancel_task(task_id: int, db=Depends(get_db), user=Depends(get_current_user)):
    await require_feature(db, user, "selection")
    return await cancel_one(db, user.id, SelectionTask, task_id, _running_tasks)


@router.get("/tasks", response_model=SelectionTaskListOut)
async def list_tasks_route(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str = Query(""),
    db=Depends(get_db), user=Depends(get_current_user),
):
    total, rows = await list_tasks(db, user.id, SelectionTask, page, page_size, status)
    return TaskListOut(total=total, items=list(rows))


@router.get("/tasks/{task_id}", response_model=TaskOut)
async def get_task(task_id: int, db=Depends(get_db), user=Depends(get_current_user)):
    return await get_one(db, user.id, SelectionTask, task_id)


@router.get("/tasks/{task_id}/products")
async def get_task_products(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = await get_one(db, user.id, SelectionTask, task_id)
    result = json.loads(task.result_json or "{}")
    product_ids = result.get("product_ids", [])
    if not product_ids:
        return []
    products = (await db.execute(
        select(Product)
        .where(Product.id.in_(product_ids), Product.user_id == user.id)
        .order_by(desc(Product.created_at))
    )).scalars().all()
    return list(products)


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: int, db=Depends(get_db), user=Depends(get_current_user)):
    await require_feature(db, user, "selection")
    return await delete_one(db, user.id, SelectionTask, task_id)
