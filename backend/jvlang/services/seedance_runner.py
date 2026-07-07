"""AI 商品视频生成执行器 — 通过 Agent RPC 在本地执行 Seedance 管线"""
import asyncio
import json
import logging
from datetime import datetime

from jvlang.database import async_session
from jvlang.models import SeedanceTask
from jvlang.agent_registry import agent_registry, AgentNotConnected
from jvlang.config import ARK_API_KEY

logger = logging.getLogger("seedance.runner")

# OSS 配置（复用项目环境变量）
import os
OSS_BUCKET = os.getenv("OSS_BUCKET", "jvlangai-downloads")
OSS_ENDPOINT = os.getenv("OSS_ENDPOINT", "https://oss-cn-hangzhou.aliyuncs.com")
OSS_AK = os.getenv("OSS_ACCESS_KEY_ID", "")
OSS_SK = os.getenv("OSS_ACCESS_KEY_SECRET", "")


async def run_seedance_video(task_id: int):
    async with async_session() as db:
        task = await db.get(SeedanceTask, task_id)
        if not task:
            return
        task.status = "running"
        task.started_at = datetime.now()
        task.progress_pct = 5
        await db.commit()

    if not task.user_id:
        async with async_session() as db:
            task = await db.get(SeedanceTask, task_id)
            task.status = "failed"
            task.error_msg = "任务缺少用户关联"
            task.finished_at = datetime.now()
            await db.commit()
        return

    try:
        conn = agent_registry.get_any_for_user(task.user_id)
    except AgentNotConnected:
        async with async_session() as db:
            task = await db.get(SeedanceTask, task_id)
            task.status = "failed"
            task.error_msg = "本地代理未连接，请先下载并运行 jvlang-agent.exe"
            task.finished_at = datetime.now()
            await db.commit()
        return

    config = json.loads(task.config_json or "{}")

    params = {
        "model_image_path": config.get("model_image_path", ""),
        "dance_video_path": config.get("dance_video_path", ""),
        "prompt": config.get("prompt", ""),
        "ratio": config.get("ratio", "9:16"),
        "resolution": config.get("resolution", "720p"),
        "duration": int(config.get("duration", 5)),
        "output_dir": config.get("output_dir", ""),
        "api_key": ARK_API_KEY,
        "oss_bucket": OSS_BUCKET,
        "oss_endpoint": OSS_ENDPOINT,
        "oss_ak": OSS_AK,
        "oss_sk": OSS_SK,
    }

    try:
        result = await agent_registry.call(
            conn.agent_id, "seedance_video", params, timeout=2400.0,
        )
    except asyncio.CancelledError:
        async with async_session() as db:
            task = await db.get(SeedanceTask, task_id)
            task.status = "failed"
            task.error_msg = "用户取消"
            task.finished_at = datetime.now()
            await db.commit()
        raise
    except Exception as e:
        async with async_session() as db:
            task = await db.get(SeedanceTask, task_id)
            task.status = "failed"
            task.error_msg = f"Agent 调用失败: {str(e)[:300]}"
            task.finished_at = datetime.now()
            await db.commit()
        return

    if not result or not result.get("success"):
        async with async_session() as db:
            task = await db.get(SeedanceTask, task_id)
            task.status = "failed"
            task.error_msg = (result or {}).get("error", "视频生成失败")[:500]
            task.finished_at = datetime.now()
            await db.commit()
        return

    async with async_session() as db:
        task = await db.get(SeedanceTask, task_id)
        task.status = "done"
        task.progress_pct = 100
        task.result_json = json.dumps({
            "output_path": result.get("output_path", ""),
            "cost_rmb": result.get("cost_rmb", 0),
        }, ensure_ascii=False)
        task.finished_at = datetime.now()
        await db.commit()
