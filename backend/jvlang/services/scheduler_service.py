from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from datetime import datetime

scheduler = AsyncIOScheduler(timezone="Asia/Shanghai")


def schedule_once(task_id: int, run_at: datetime) -> None:
    from jvlang.services.task_executor import execute_task_background
    job_id = f"task_{task_id}"
    scheduler.add_job(
        execute_task_background,
        trigger=DateTrigger(run_date=run_at),
        args=[task_id],
        id=job_id,
        replace_existing=True,
    )


def schedule_cron(task_id: int, cron_expr: str) -> None:
    from jvlang.services.task_executor import execute_task_background
    job_id = f"task_{task_id}"
    parts = cron_expr.strip().split()
    if len(parts) == 5:
        minute, hour, day, month, day_of_week = parts
        scheduler.add_job(
            execute_task_background,
            trigger=CronTrigger(
                minute=minute, hour=hour, day=day, month=month, day_of_week=day_of_week
            ),
            args=[task_id],
            id=job_id,
            replace_existing=True,
        )


def remove_job(task_id: int) -> None:
    job_id = f"task_{task_id}"
    try:
        scheduler.remove_job(job_id)
    except Exception:
        pass


# ─── 选品模块定时任务 ───

@scheduler.scheduled_job("cron", hour=5, minute=0, id="selection_trends_daily")
async def _selection_trends_daily():
    from jvlang.services.selection.trend_collector import collect_daily_trends
    await collect_daily_trends()

@scheduler.scheduled_job("cron", minute=0, hour="*/2", id="selection_trends_realtime")
async def _selection_trends_realtime():
    from jvlang.services.selection.trend_collector import collect_realtime_trends
    await collect_realtime_trends()

@scheduler.scheduled_job("cron", minute="*/15", id="selection_pick_detail_refetch")
async def _selection_pick_refetch():
    from jvlang.services.selection.pick_refetcher import refetch_pending_picks
    await refetch_pending_picks(limit=20)

@scheduler.scheduled_job("cron", hour=3, minute=0, id="selection_gc")
async def _selection_gc():
    from jvlang.services.selection.gc import gc_old_data
    await gc_old_data()

@scheduler.scheduled_job("cron", hour="*/6", id="selection_cost_alert")
async def _selection_cost_alert():
    from jvlang.services.selection.cost_monitor import alert_if_overcost
    await alert_if_overcost(daily_threshold_rmb=50.0)
