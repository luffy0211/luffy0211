"""选品模块 REST API — 3e3e 选品"""
import asyncio
import json
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, func, desc

from jvlang.database import async_session
from jvlang.models import SelectionTask, User, Product
from jvlang.routers.auth import get_current_user

router = APIRouter()

ACTIVE_STATUSES = ["pending", "running"]
MAX_CONCURRENT = 3


# ═══════════════════════════════════════
# Schemas
# ═══════════════════════════════════════

class TaskOut(BaseModel):
    id: int
    user_id: int
    status: str
    error_msg: str
    progress_pct: int
    result_json: str
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class TaskListOut(BaseModel):
    total: int
    items: list[TaskOut]


# ═══════════════════════════════════════
# Endpoints
# ═══════════════════════════════════════

@router.post("/tasks", response_model=TaskOut, status_code=201)
async def create_task(user: User = Depends(get_current_user)):
    async with async_session() as session:
        active_count = (await session.execute(
            select(func.count(SelectionTask.id))
            .where(SelectionTask.user_id == user.id, SelectionTask.status.in_(ACTIVE_STATUSES))
        )).scalar() or 0
        if active_count >= MAX_CONCURRENT:
            raise HTTPException(429, f"你已有 {active_count} 个进行中的任务，最多同时 {MAX_CONCURRENT} 个")

        task = SelectionTask(user_id=user.id, status="pending")
        session.add(task)
        await session.commit()
        await session.refresh(task)

    from jvlang.services.selection.runner import run_selection
    asyncio.create_task(run_selection(task.id))

    return task


@router.get("/tasks", response_model=TaskListOut)
async def list_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str = Query(""),
    user: User = Depends(get_current_user),
):
    async with async_session() as session:
        query = select(SelectionTask).where(SelectionTask.user_id == user.id)
        count_q = select(func.count(SelectionTask.id)).where(SelectionTask.user_id == user.id)

        if status:
            query = query.where(SelectionTask.status == status)
            count_q = count_q.where(SelectionTask.status == status)

        total = (await session.execute(count_q)).scalar() or 0
        rows = (await session.execute(
            query.order_by(desc(SelectionTask.created_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )).scalars().all()

    return TaskListOut(total=total, items=list(rows))


@router.get("/tasks/{task_id}", response_model=TaskOut)
async def get_task(task_id: int, user: User = Depends(get_current_user)):
    async with async_session() as session:
        task = await session.get(SelectionTask, task_id)
        if not task or task.user_id != user.id:
            raise HTTPException(404, "任务不存在")
    return task


@router.get("/tasks/{task_id}/products")
async def get_task_products(task_id: int, user: User = Depends(get_current_user)):
    from jvlang.routers.products import ProductOut

    async with async_session() as session:
        task = await session.get(SelectionTask, task_id)
        if not task or task.user_id != user.id:
            raise HTTPException(404, "任务不存在")

        result = json.loads(task.result_json or "{}")
        product_ids = result.get("product_ids", [])

        if not product_ids:
            return []

        products = (await session.execute(
            select(Product)
            .where(Product.id.in_(product_ids), Product.user_id == user.id)
            .order_by(desc(Product.created_at))
        )).scalars().all()

    return list(products)


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: int, user: User = Depends(get_current_user)):
    async with async_session() as session:
        task = await session.get(SelectionTask, task_id)
        if not task or task.user_id != user.id:
            raise HTTPException(404, "任务不存在")
        if task.status in ACTIVE_STATUSES:
            raise HTTPException(400, "任务正在执行中，无法删除")

        await session.delete(task)
        await session.commit()

    return {"message": "已删除"}
