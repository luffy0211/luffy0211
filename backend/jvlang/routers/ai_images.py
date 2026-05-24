"""AI 图片处理 API"""
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from jvlang.database import async_session
from jvlang.models import Task, User
from jvlang.routers.auth import get_current_user

router = APIRouter(prefix="/ai", tags=["ai-images"])


class ProcessRequest(BaseModel):
    product_ids: list[int]
    scene: str = "outdoor"
    preview: bool = False
    force: bool = False


@router.post("/process-images")
async def start_ai_process(req: ProcessRequest, user: User = Depends(get_current_user)):
    if req.scene not in ("outdoor", "studio", "indoor", "store"):
        raise HTTPException(400, "无效的场景类型")
    if not req.product_ids:
        raise HTTPException(400, "请选择至少一个商品")

    async with async_session() as db:
        task = Task(
            user_id=user.id,
            type="ai-process",
            status="pending",
            config_json=json.dumps({
                "product_ids": req.product_ids,
                "scene": req.scene,
                "preview": req.preview,
                "force": req.force,
            }),
        )
        db.add(task)
        await db.commit()
        await db.refresh(task)

    from jvlang.services.task_executor import execute_task_background
    execute_task_background(task.id)
    return {"ok": True, "task_id": task.id}


@router.get("/process-images/{task_id}")
async def get_ai_process_progress(task_id: int, user: User = Depends(get_current_user)):
    async with async_session() as db:
        task = await db.get(Task, task_id)
        if not task or task.user_id != user.id:
            raise HTTPException(404, "任务不存在")

        result = json.loads(task.result_json or "{}")
        return {
            "ok": True,
            "task": {
                "id": task.id,
                "status": task.status,
                "progress": {
                    "total_products": result.get("total_products", 0),
                    "completed_products": result.get("completed_products", 0),
                    "total_images": result.get("total_images", 0),
                    "current_product_id": result.get("current_product_id"),
                    "current_product_title": result.get("current_product_title", ""),
                },
                "result": {
                    "success_count": result.get("success_count", 0),
                    "failed_count": result.get("failed_count", 0),
                    "skipped_count": result.get("skipped_count", 0),
                },
            },
        }


@router.post("/process-images/{task_id}/cancel")
async def cancel_ai_process(task_id: int, user: User = Depends(get_current_user)):
    async with async_session() as db:
        task = await db.get(Task, task_id)
        if not task or task.user_id != user.id:
            raise HTTPException(404, "任务不存在")
        if task.status in ("done", "failed", "cancelled"):
            raise HTTPException(400, "任务已结束，无法取消")
        task.status = "cancelled"
        await db.commit()
    return {"ok": True}
