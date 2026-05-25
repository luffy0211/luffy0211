"""
笔记发布 Pipeline — 5步编排。

[1/5] 准备数据 → [2/5] AI文案 → [3/5] AI图片 → [4/5] 后处理 → [5/5] 发布

移植自 xhs-automation/note/pipeline/note-pipeline.js。
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import threading
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from jvlang.models import Product

logger = logging.getLogger("note_pipeline")

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GEN_DIR = os.path.join(ROOT_DIR, "data", "generated")
RESULTS_DIR = os.path.join(ROOT_DIR, "data", "results")
MODELS_DIR = os.path.join(ROOT_DIR, "data", "models")
REFS_DIR = os.path.join(ROOT_DIR, "data", "references")

# ── 任务状态存储（内存）────────────────────────────────────────────────────

_task_status: dict[str, dict] = {}
# task_id → user_id 映射，用于 status/history 鉴权
_task_owner: dict[str, int] = {}


def get_task_status(task_id: str) -> dict | None:
    return _task_status.get(task_id)


def get_task_owner(task_id: str) -> int | None:
    return _task_owner.get(task_id)


def execute_note_task_background(
    task_id: str,
    user_id: int,
    product: Product | None = None,
    title: str = "",
    content: str = "",
    tags: list[str] | None = None,
    images: list[str] | None = None,
    product_name: str = "",
    dry_run: bool = False,
) -> None:
    """在后台线程中执行笔记发布 pipeline。"""

    def _target():
        if sys.platform.startswith("win"):
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(run_note_pipeline(
                task_id=task_id,
                user_id=user_id,
                product=product,
                title=title,
                content=content,
                tags=tags or [],
                images=images or [],
                product_name=product_name,
                dry_run=dry_run,
            ))
        finally:
            loop.close()

    t = threading.Thread(target=_target, daemon=True)
    t.start()


async def run_note_pipeline(
    task_id: str,
    user_id: int,
    product: Product | None = None,
    title: str = "",
    content: str = "",
    tags: list[str] | None = None,
    images: list[str] | None = None,
    product_name: str = "",
    dry_run: bool = False,
) -> None:
    """执行笔记发布 pipeline — 云端做文案生成，实际发布委派给 agent。

    步骤：
      [1/3] 云端：准备数据 + 选图
      [2/3] 云端：DeepSeek-V4 生成标题/内容/标签/置顶评论（如未提供）
      [3/3] Agent RPC：优选AI生图 + 裁切3:4 + CloakBrowser发布
    """
    tags = tags or []
    images = images or []

    _task_status[task_id] = {"status": "running", "step": 0, "total": 3, "message": "准备中"}
    _task_owner[task_id] = user_id

    os.makedirs(RESULTS_DIR, exist_ok=True)
    user_results_dir = os.path.join(RESULTS_DIR, f"user_{user_id}")
    os.makedirs(user_results_dir, exist_ok=True)
    result_file = os.path.join(user_results_dir, f"result_{task_id}.json")

    def _save_result(payload: dict):
        with open(result_file, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    try:
        # ══════════════════════════════════════════════════════════════════════
        # [1/3] 准备数据 + 选图
        # ══════════════════════════════════════════════════════════════════════
        _update_status(task_id, 1, 3, "准备商品数据")

        if product:
            product_dict = {
                "name": product.title or "",
                "category": "童装",
                "price": product.price or "",
                "style": product.style or "",
                "season": product.season or "",
                "material": product.material or "",
                "color": product.color or "",
                "sizes": product.height or "",
            }

            # 主图路径直接传给 agent — 不验证 os.path.exists（云端不一定有这些文件）
            main_images = product.main_images or ""
            if main_images and not images:
                images = [p.strip() for p in main_images.split(";") if p.strip()]

            if not product_name:
                product_name = product.title or ""
        else:
            product_dict = {"name": title or "商品", "category": "童装", "price": ""}

        # ══════════════════════════════════════════════════════════════════════
        # [2/3] DeepSeek-V4 文案生成（云端）
        # ══════════════════════════════════════════════════════════════════════
        _update_status(task_id, 2, 3, "DeepSeek-V4 生成种草文案...")

        pinned_comment = ""
        if not title or not content:
            try:
                from jvlang.ai.note_copywriter import generate_note
                note = await generate_note(product_dict, [])
                title = note["title"]
                content = note["content"]
                tags = note["tags"]
                pinned_comment = note.get("pinned_comment", "")
                logger.info(f"[Pipeline] 标题: {title}")
            except Exception as e:
                logger.error(f"[Pipeline] DeepSeek-V4 文案生成失败: {e}，使用手动输入")

        # ══════════════════════════════════════════════════════════════════════
        # [3/3] Agent RPC：图片处理 + Playwright 发布
        # ══════════════════════════════════════════════════════════════════════
        _update_status(task_id, 3, 3, "委派 Agent 发布...")

        if not images:
            _update_status(task_id, 3, 3, "失败: 没有图片", "failed")
            _save_result({
                "task_id": task_id, "user_id": user_id, "success": False,
                "error": "没有图片可发布", "title": title, "content": content,
                "tags": tags, "pinned_comment": pinned_comment,
                "published_at": datetime.now().isoformat(),
            })
            return

        from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError

        try:
            conn = agent_registry.get_any_for_user(user_id)
        except AgentNotConnected:
            msg = "本地代理未连接，请先下载并运行 jvlang-agent.exe"
            _update_status(task_id, 3, 3, f"失败: {msg}", "failed")
            _save_result({
                "task_id": task_id, "user_id": user_id, "success": False,
                "error": msg, "title": title, "content": content,
                "tags": tags, "pinned_comment": pinned_comment,
                "published_at": datetime.now().isoformat(),
            })
            return

        try:
            result = await agent_registry.call(
                conn.agent_id,
                "publish_note",
                {
                    "title": title,
                    "content": content,
                    "tags": tags,
                    "images": images,
                    "product_name": product_name,
                    "dry_run": dry_run,
                    "pinned_comment": pinned_comment,
                },
                timeout=600.0,
            )
        except AgentCallError as e:
            result = {"success": False, "error": str(e)}
        except Exception as e:
            logger.exception("[Pipeline] agent.publish_note 调用失败")
            result = {"success": False, "error": str(e)[:500]}

        _save_result({
            "task_id": task_id,
            "user_id": user_id,
            "success": bool(result.get("success", False)),
            "title": title,
            "content": content,
            "tags": tags,
            "pinned_comment": pinned_comment,
            "images": images,
            "url": result.get("url", ""),
            "error": result.get("error", ""),
            "published_at": datetime.now().isoformat(),
        })

        if result.get("success"):
            _update_status(task_id, 3, 3, "发布成功", "done")
            logger.info(f"[Pipeline] 笔记发布成功: {result.get('url', '')}")
        else:
            _update_status(task_id, 3, 3, f"发布失败: {result.get('error', '未知')}", "failed")
            logger.error(f"[Pipeline] 笔记发布失败: {result.get('error', '')}")

    except Exception as e:
        logger.exception(f"[Pipeline] 任务 {task_id} 异常")
        _update_status(task_id, 0, 3, str(e)[:200], "failed")
        _save_result(
            {"task_id": task_id, "user_id": user_id, "success": False, "error": str(e)[:500]}
        )


def _update_status(task_id: str, step: int, total: int, message: str, status: str = "running"):
    _task_status[task_id] = {
        "task_id": task_id,
        "status": status,
        "step": step,
        "total": total,
        "message": message,
        "updated_at": datetime.now().isoformat(),
    }
    logger.info(f"[Pipeline] [{step}/{total}] {message}")
