"""定期清理卡住的任务。

不同任务的合法运行时长差异很大，不能用一个 30 分钟阈值处理所有
running 任务；否则会误杀物流导出、售后查询、选品、生图等长 RPC。
"""
import json
import logging
import math
from datetime import datetime, timedelta

from sqlalchemy import select
from jvlang.database import async_session
from jvlang.models import Task, SelectionTask, BatchImageTask, SeedanceTask

logger = logging.getLogger("jvlang.task_cleanup")

STUCK_MODELS = [Task, SelectionTask, BatchImageTask, SeedanceTask]
DEFAULT_TIMEOUT_MINUTES = 30
CLEANUP_GRACE_MINUTES = 10

_SECONDS_PER_MINUTE = 60.0

_TASK_TYPE_TIMEOUT_SECONDS = {
    # Per-item crawl RPC is 120s; crawl tasks accept up to 200 URLs.
    "crawl": 200 * 120.0,
    # Upload is one RPC per platform group; upload tasks accept up to 10 platforms.
    "upload": 10 * 600.0,
    "tracking-export": 7200.0,
    "tracking-export-unmarked": 7200.0,
    "after-sale-query": 3600.0,
    # Backend-side image process can handle up to 50 images, each API attempt is 180s
    # with two retries. Keep cleanup behind that worst-case budget.
    "ai-process": 50 * 180.0 * 3,
}

_MODEL_TIMEOUT_SECONDS = {
    SelectionTask: 3600.0,
    BatchImageTask: 3600.0,
    SeedanceTask: 2400.0,
}


def _minutes_with_grace(seconds: float) -> int:
    return math.ceil(seconds / _SECONDS_PER_MINUTE) + CLEANUP_GRACE_MINUTES


def _timeout_minutes_for_task(task) -> int:
    if isinstance(task, Task):
        seconds = _TASK_TYPE_TIMEOUT_SECONDS.get(task.type)
        if seconds is not None:
            return _minutes_with_grace(seconds)
        return DEFAULT_TIMEOUT_MINUTES

    for model, seconds in _MODEL_TIMEOUT_SECONDS.items():
        if isinstance(task, model):
            return _minutes_with_grace(seconds)
    return DEFAULT_TIMEOUT_MINUTES


def _write_failure_reason(task, message: str, timeout_minutes: int) -> None:
    if hasattr(task.__class__, "error_msg"):
        task.error_msg = message
        return

    if not hasattr(task.__class__, "result_json"):
        return

    try:
        result = json.loads(task.result_json or "{}")
        if not isinstance(result, dict):
            result = {}
    except Exception:
        result = {}
    result["error"] = message
    result["cleanup"] = {"timeout_minutes": timeout_minutes}
    task.result_json = json.dumps(result, ensure_ascii=False)


async def cleanup_stuck_tasks():
    now = datetime.now()
    async with async_session() as session:
        cleaned = 0
        for model in STUCK_MODELS:
            try:
                result = await session.execute(
                    select(model).where(
                        model.status == "running",
                        model.started_at.isnot(None),
                    )
                )
                running = result.scalars().all()
                for task in running:
                    timeout_minutes = _timeout_minutes_for_task(task)
                    cutoff = now - timedelta(minutes=timeout_minutes)
                    if task.started_at >= cutoff:
                        continue
                    message = f"Task timed out after {timeout_minutes}min"
                    task.status = "failed"
                    _write_failure_reason(task, message, timeout_minutes)
                    task.finished_at = now
                    cleaned += 1
            except Exception:
                logger.exception(f"[task-cleanup] 扫描 {model.__tablename__} 失败")
        if cleaned:
            try:
                await session.commit()
                logger.info(f"[task-cleanup] {cleaned} 个超时任务已标记为失败")
            except Exception:
                logger.exception("[task-cleanup] commit failed, will retry next cycle")
