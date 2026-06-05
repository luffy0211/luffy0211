"""批量 AI 模特生图 REST API."""
import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from jvlang.database import get_db
from jvlang.models import BatchImageTask, User
from jvlang.routers.auth import get_current_user
from jvlang.routers._task_helpers import (
    check_concurrency,
    list_tasks,
    get_one,
    delete_one,
    cancel_one,
)
from jvlang.services.capability_service import get_limit, require_feature
from jvlang.schemas.common import BaseTaskOut as TaskOut, TaskListOut


BatchImageTaskListOut = TaskListOut[TaskOut]

router = APIRouter()

MAX_CONCURRENT = 3
BATCH_IMAGE_CONCURRENCY = 5
_running_tasks: dict[int, asyncio.Task] = {}


class CreateTaskBody(BaseModel):
    clothing_folder: str
    ref_folder: str
    output_dir: str = ""
    prompt: str = ""
    retries: int = 2
    timeout: int = 240


@router.post("/tasks", response_model=TaskOut, status_code=201)
async def create_task(
    body: CreateTaskBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await require_feature(db, user, "batch_image")
    max_concurrent = await get_limit(db, user, "batch_image.max_concurrent", MAX_CONCURRENT)
    worker_concurrency = await get_limit(db, user, "batch_image.worker_concurrency", BATCH_IMAGE_CONCURRENCY)
    await check_concurrency(db, user.id, BatchImageTask, max_concurrent)
    if not body.clothing_folder:
        raise HTTPException(400, "请填写服装锚点文件夹路径")
    if not body.ref_folder:
        raise HTTPException(400, "请填写参考图文件夹路径")

    config = body.model_dump()
    config["concurrency"] = worker_concurrency
    task = BatchImageTask(
        user_id=user.id,
        status="pending",
        config_json=json.dumps(config, ensure_ascii=False),
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    from jvlang.services.batch_image_runner import run_batch_image

    bg_task = asyncio.create_task(run_batch_image(task.id))
    _running_tasks[task.id] = bg_task
    bg_task.add_done_callback(lambda _t: _running_tasks.pop(task.id, None))
    return task


@router.post("/tasks/{task_id}/cancel")
async def cancel_task(task_id: int, db=Depends(get_db), user=Depends(get_current_user)):
    return await cancel_one(db, user.id, BatchImageTask, task_id, _running_tasks)


@router.get("/tasks", response_model=BatchImageTaskListOut)
async def list_tasks_route(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str = Query(""),
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    total, rows = await list_tasks(db, user.id, BatchImageTask, page, page_size, status)
    return TaskListOut(total=total, items=list(rows))


@router.get("/tasks/{task_id}", response_model=TaskOut)
async def get_task(task_id: int, db=Depends(get_db), user=Depends(get_current_user)):
    return await get_one(db, user.id, BatchImageTask, task_id)


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: int, db=Depends(get_db), user=Depends(get_current_user)):
    return await delete_one(db, user.id, BatchImageTask, task_id)
