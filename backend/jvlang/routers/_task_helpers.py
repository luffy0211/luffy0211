"""共享后台任务 CRUD 辅助函数 — batch_image / seedance / selection 共用"""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

ACTIVE_STATUSES = ["pending", "running"]


async def check_concurrency(
    db: AsyncSession, user_id: int, model_cls: Any,
    max_concurrent: int = 3,
) -> int:
    """返回当前进行中的任务数；超过上限抛出 429"""
    active_count = (await db.execute(
        select(func.count(model_cls.id))
        .where(model_cls.user_id == user_id, model_cls.status.in_(ACTIVE_STATUSES))
    )).scalar() or 0
    if active_count >= max_concurrent:
        raise HTTPException(429, f"已有 {active_count} 个进行中的任务，最多 {max_concurrent} 个")
    return active_count


async def list_tasks(
    db: AsyncSession, user_id: int, model_cls: Any,
    page: int = 1, page_size: int = 20, status: str = "",
):
    """通用分页列表查询"""
    query = select(model_cls).where(model_cls.user_id == user_id)
    count_q = select(func.count(model_cls.id)).where(model_cls.user_id == user_id)
    if status:
        query = query.where(model_cls.status == status)
        count_q = count_q.where(model_cls.status == status)
    total = (await db.execute(count_q)).scalar() or 0
    rows = (await db.execute(
        query.order_by(desc(model_cls.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
    )).scalars().all()
    return total, rows


async def get_one(
    db: AsyncSession, user_id: int, model_cls: Any, task_id: int,
) -> Any:
    """获取单个任务；不存在或不属于当前用户则抛出 404"""
    task = await db.get(model_cls, task_id)
    if not task or task.user_id != user_id:
        raise HTTPException(404, "任务不存在")
    return task


async def delete_one(
    db: AsyncSession, user_id: int, model_cls: Any, task_id: int,
) -> dict:
    """删除任务；正在运行的拒绝删除"""
    task = await get_one(db, user_id, model_cls, task_id)
    if task.status in ACTIVE_STATUSES:
        raise HTTPException(400, "任务正在执行中，无法删除")
    await db.delete(task)
    await db.commit()
    return {"message": "已删除"}


async def cancel_one(
    db: AsyncSession, user_id: int, model_cls: Any, task_id: int,
    running_tasks: dict[int, asyncio.Task],
) -> dict:
    """取消任务；优先 cancel asyncio Task，否则标记为 failed"""
    task = await get_one(db, user_id, model_cls, task_id)
    if task.status not in ACTIVE_STATUSES:
        raise HTTPException(400, "任务未在运行中")
    t = running_tasks.get(task_id)
    if t and not t.done():
        t.cancel()
        return {"message": "已取消"}
    task.status = "failed"
    task.error_msg = "用户取消"
    task.finished_at = datetime.now()
    await db.commit()
    return {"message": "已取消（任务已不在运行）"}
