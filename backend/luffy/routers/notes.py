"""
笔记发布 API。

POST /api/luffy/notes/publish   — 创建笔记发布任务
GET  /api/luffy/notes/status/{id} — 查询发布状态
GET  /api/luffy/notes/history   — 发布历史列表
"""

import json
import logging
import os
import time

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from luffy.database import get_db
from luffy.models import User, Product
from luffy.routers.auth import get_current_user

logger = logging.getLogger("luffy.notes")

router = APIRouter(tags=["notes"])

RESULTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "results")


class PublishNoteRequest(BaseModel):
    product_id: int = None  # 从已有商品数据创建笔记
    title: str = ""
    content: str = ""
    tags: list[str] = []
    images: list[str] = []  # 图片路径列表
    product_name: str = ""  # 挂链接用
    dry_run: bool = False


class PublishNoteResponse(BaseModel):
    success: bool
    task_id: str = ""
    message: str = ""


@router.post("/publish", response_model=PublishNoteResponse)
async def create_note_publish(
    body: PublishNoteRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """创建笔记发布任务。

    如果提供 product_id，则从商品数据自动生成文案和图片。
    否则使用传入的 title/content/images。
    """
    task_id = f"note_{int(__import__('time').time())}"

    # 如果指定了商品，先查商品信息
    product = None
    if body.product_id:
        result = await db.execute(select(Product).where(Product.id == body.product_id))
        product = result.scalars().first()
        if not product:
            raise HTTPException(404, "商品不存在")
        if product.user_id != user.id:
            raise HTTPException(403, "无权访问该商品")

    # 在后台线程执行
    from luffy.services.note_pipeline import execute_note_task_background
    execute_note_task_background(
        task_id=task_id,
        user_id=user.id,
        product=product,
        title=body.title,
        content=body.content,
        tags=body.tags,
        images=body.images,
        product_name=body.product_name,
        dry_run=body.dry_run,
    )

    return PublishNoteResponse(
        success=True,
        task_id=task_id,
        message=f"笔记发布任务已创建 (task_id={task_id})",
    )


@router.get("/status/{task_id}")
async def get_note_status(task_id: str, user: User = Depends(get_current_user)):
    """查询笔记发布状态。"""
    from luffy.services.note_pipeline import get_task_status
    status = get_task_status(task_id)
    if not status:
        raise HTTPException(404, "任务不存在")
    return status


@router.get("/history")
async def get_note_history(
    user: User = Depends(get_current_user),
    limit: int = Query(20, ge=1, le=100),
):
    """获取笔记发布历史（从 data/results/ 读取 JSON 结果文件）。"""
    history = []
    if os.path.isdir(RESULTS_DIR):
        files = sorted(
            [f for f in os.listdir(RESULTS_DIR) if f.startswith("result_") and f.endswith(".json")],
            reverse=True,
        )[:limit]
        for fname in files:
            try:
                with open(os.path.join(RESULTS_DIR, fname), encoding="utf-8") as f:
                    data = json.load(f)
                history.append({
                    "task_id": data.get("task_id", ""),
                    "success": data.get("success", False),
                    "title": data.get("title", ""),
                    "tags": data.get("tags", []),
                    "images": data.get("images", []),
                    "url": data.get("url", ""),
                    "error": data.get("error", ""),
                    "published_at": data.get("published_at", ""),
                })
            except Exception:
                pass
    return {"items": history, "total": len(history)}
