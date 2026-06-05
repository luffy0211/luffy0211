"""AI 商品视频生成 REST API (Seedance 2.0)"""
import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from jvlang.database import get_db
from jvlang.models import SeedanceTask, User
from jvlang.routers.auth import get_current_user
from jvlang.routers._task_helpers import (
    check_concurrency, list_tasks, get_one, delete_one, cancel_one,
)
from jvlang.services.capability_service import get_limit, require_feature
from jvlang.schemas.common import BaseTaskOut as TaskOut, TaskListOut

SeedanceTaskListOut = TaskListOut[TaskOut]

router = APIRouter()

MAX_CONCURRENT = 2
_running_tasks: dict[int, asyncio.Task] = {}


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
    await require_feature(db, user, "seedance")
    max_concurrent = await get_limit(db, user, "seedance.max_concurrent", MAX_CONCURRENT)
    await check_concurrency(db, user.id, SeedanceTask, max_concurrent)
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
async def cancel_task(task_id: int, db=Depends(get_db), user=Depends(get_current_user)):
    return await cancel_one(db, user.id, SeedanceTask, task_id, _running_tasks)


@router.get("/tasks", response_model=SeedanceTaskListOut)
async def list_tasks_route(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str = Query(""),
    db=Depends(get_db), user=Depends(get_current_user),
):
    total, rows = await list_tasks(db, user.id, SeedanceTask, page, page_size, status)
    return TaskListOut(total=total, items=list(rows))


@router.get("/tasks/{task_id}", response_model=TaskOut)
async def get_task(task_id: int, db=Depends(get_db), user=Depends(get_current_user)):
    return await get_one(db, user.id, SeedanceTask, task_id)


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: int, db=Depends(get_db), user=Depends(get_current_user)):
    return await delete_one(db, user.id, SeedanceTask, task_id)
