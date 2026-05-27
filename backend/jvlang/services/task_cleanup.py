"""定期清理卡住的任务（Agent 断连后 30 分钟自动标记失败）。"""
import logging
from datetime import datetime, timedelta

from sqlalchemy import select
from jvlang.database import async_session
from jvlang.models import Task, SelectionTask, BatchImageTask, SeedanceTask

logger = logging.getLogger("jvlang.task_cleanup")

STUCK_MODELS = [Task, SelectionTask, BatchImageTask, SeedanceTask]
TIMEOUT_MINUTES = 30


async def cleanup_stuck_tasks():
    cutoff = datetime.now() - timedelta(minutes=TIMEOUT_MINUTES)
    async with async_session() as session:
        cleaned = 0
        for model in STUCK_MODELS:
            try:
                result = await session.execute(
                    select(model).where(
                        model.status == "running",
                        model.started_at.isnot(None),
                        model.started_at < cutoff,
                    )
                )
                stuck = result.scalars().all()
                for task in stuck:
                    task.status = "failed"
                    task.error_msg = f"Agent disconnected, task timed out ({TIMEOUT_MINUTES}min)"
                    task.finished_at = datetime.now()
                    cleaned += 1
            except Exception:
                logger.exception(f"[task-cleanup] 扫描 {model.__tablename__} 失败")
        if cleaned:
            try:
                await session.commit()
                logger.info(f"[task-cleanup] {cleaned} 个卡住任务已标记为失败")
            except Exception:
                logger.exception("[task-cleanup] commit failed, will retry next cycle")
