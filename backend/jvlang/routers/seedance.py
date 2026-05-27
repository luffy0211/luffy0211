"""AI 商品视频生成 REST API (Seedance 2.0)"""
import asyncio
import json
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from jvlang.database import get_db
from jvlang.models import SeedanceTask, User
from jvlang.routers.auth import get_current_user

router = APIRouter()

ACTIVE_STATUSES = ["pending", "running"]
MAX_CONCURRENT = 2
_running_tasks: dict[int, asyncio.Task] = {}


class TaskOut(BaseModel):
    id: int
    user_id: int
    status: str
    error_msg: str
    progress_pct: int
    config_json: str
    result_json: str
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


class TaskListOut(BaseModel):
    total: int
    items: list[TaskOut]


class CreateTaskBody(BaseModel):
    model_image_path: str
    dance_video_path: str
    prompt: str = ""
    ratio: str = "9:16"
    resolution: str = "720p"
    duration: int = 5
    output_dir: str = ""


@router.post("/tasks", response_model=TaskOut, status_code=201)
async def create_task(
    body: CreateTaskBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    active_count = (await db.execute(
        select(func.count(SeedanceTask.id))
        .where(SeedanceTask.user_id == user.id, SeedanceTask.status.in_(ACTIVE_STATUSES))
    )).scalar() or 0
    if active_count >= MAX_CONCURRENT:
        raise HTTPException(429, f"已有 {active_count} 个进行中的任务，最多同时 {MAX_CONCURRENT} 个")

    if not body.model_image_path:
        raise HTTPException(400, "请填写模特图路径")
    if not body.dance_video_path:
        raise HTTPException(400, "请填写舞蹈视频路径")

    task = SeedanceTask(
        user_id=user.id,
        status="pending",
        config_json=json.dumps(body.model_dump(), ensure_ascii=False),
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    from jvlang.services.seedance_runner import run_seedance_video
    bg_task = asyncio.create_task(run_seedance_video(task.id))
    _running_tasks[task.id] = bg_task
    bg_task.add_done_callback(lambda _t: _running_tasks.pop(task.id, None))

    return task


@router.post("/tasks/{task_id}/cancel")
async def cancel_task(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = await db.get(SeedanceTask, task_id)
    if not task or task.user_id != user.id:
        raise HTTPException(404, "任务不存在")
    if task.status not in ACTIVE_STATUSES:
        raise HTTPException(400, "任务未在运行中")

    t = _running_tasks.get(task_id)
    if t and not t.done():
        t.cancel()
        return {"message": "已取消"}
    else:
        task.status = "failed"
        task.error_msg = "用户取消"
        task.finished_at = datetime.now()
        await db.commit()
        return {"message": "已取消（任务已不在运行）"}


@router.get("/tasks", response_model=TaskListOut)
async def list_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str = Query(""),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(SeedanceTask).where(SeedanceTask.user_id == user.id)
    count_q = select(func.count(SeedanceTask.id)).where(SeedanceTask.user_id == user.id)

    if status:
        query = query.where(SeedanceTask.status == status)
        count_q = count_q.where(SeedanceTask.status == status)

    total = (await db.execute(count_q)).scalar() or 0
    rows = (await db.execute(
        query.order_by(desc(SeedanceTask.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
    )).scalars().all()

    return TaskListOut(total=total, items=list(rows))


@router.get("/tasks/{task_id}", response_model=TaskOut)
async def get_task(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = await db.get(SeedanceTask, task_id)
    if not task or task.user_id != user.id:
        raise HTTPException(404, "任务不存在")
    return task


@router.delete("/tasks/{task_id}")
async def delete_task(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = await db.get(SeedanceTask, task_id)
    if not task or task.user_id != user.id:
        raise HTTPException(404, "任务不存在")
    if task.status in ACTIVE_STATUSES:
        raise HTTPException(400, "任务正在执行中，无法删除")

    await db.delete(task)
    await db.commit()
    return {"message": "已删除"}
