"""批量 AI 模特生图执行器 — 通过 Agent RPC 在本地批量生成"""
import asyncio
import json
import logging
from datetime import datetime

from jvlang.database import async_session
from jvlang.models import BatchImageTask
from jvlang.agent_registry import agent_registry, AgentNotConnected
from jvlang.config import OPENAI_API_KEY, OPENAI_BASE_URL, OPENAI_IMAGE_MODEL

logger = logging.getLogger("batch_image.runner")


async def run_batch_image(task_id: int):
    async with async_session() as db:
        task = await db.get(BatchImageTask, task_id)
        if not task:
            return
        task.status = "running"
        task.started_at = datetime.now()
        task.progress_pct = 5
        await db.commit()

    if not task.user_id:
        async with async_session() as db:
            task = await db.get(BatchImageTask, task_id)
            task.status = "failed"
            task.error_msg = "任务缺少用户关联"
            task.finished_at = datetime.now()
            await db.commit()
        return

    try:
        conn = agent_registry.get_any_for_user(task.user_id)
    except AgentNotConnected:
        async with async_session() as db:
            task = await db.get(BatchImageTask, task_id)
            task.status = "failed"
            task.error_msg = "本地代理未连接，请先下载并运行 jvlang-agent.exe"
            task.finished_at = datetime.now()
            await db.commit()
        return

    config = json.loads(task.config_json or "{}")

    params = {
        "clothing_folder": config.get("clothing_folder", ""),
        "model_path": config.get("model_path", ""),
        "ref_folder": config.get("ref_folder", ""),
        "prompt": config.get("prompt", ""),
        "all_refs": config.get("all_refs", False),
        "per_item": config.get("per_item", 1),
        "concurrency": config.get("concurrency", 5),
        "retries": config.get("retries", 2),
        "timeout": config.get("timeout", 180),
        "api_key": OPENAI_API_KEY,
        "api_base": OPENAI_BASE_URL,
        "model": OPENAI_IMAGE_MODEL,
    }

    try:
        result = await agent_registry.call(
            conn.agent_id, "batch_generate", params, timeout=3600.0,
        )
    except asyncio.CancelledError:
        async with async_session() as db:
            task = await db.get(BatchImageTask, task_id)
            task.status = "failed"
            task.error_msg = "用户取消"
            task.finished_at = datetime.now()
            await db.commit()
        raise
    except Exception as e:
        async with async_session() as db:
            task = await db.get(BatchImageTask, task_id)
            task.status = "failed"
            task.error_msg = f"Agent 调用失败: {str(e)[:300]}"
            task.finished_at = datetime.now()
            await db.commit()
        return

    if not result or not result.get("success"):
        async with async_session() as db:
            task = await db.get(BatchImageTask, task_id)
            task.status = "failed"
            task.error_msg = (result or {}).get("error", "批量生图失败")[:300]
            task.finished_at = datetime.now()
            await db.commit()
        return

    async with async_session() as db:
        task = await db.get(BatchImageTask, task_id)
        task.status = "done"
        task.progress_pct = 100
        task.result_json = json.dumps({
            "total": result.get("total", 0),
            "success": result.get("success_count", 0),
            "failed": result.get("failed_count", 0),
            "jobs": result.get("jobs", []),
        }, ensure_ascii=False)
        task.finished_at = datetime.now()
        await db.commit()
