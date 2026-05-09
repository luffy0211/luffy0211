import os
from datetime import datetime, timedelta
from jvlang.database import async_session
from sqlalchemy import text, select, func
from jvlang.models import SelectionTask

DAILY_BUDGET = float(os.getenv("SELECTION_LLM_DAILY_BUDGET_RMB", "50"))


async def get_today_cost() -> float:
    async with async_session() as s:
        today = datetime.now().date()
        r = await s.execute(
            select(func.coalesce(func.sum(SelectionTask.llm_total_cost_rmb), 0.0))
            .where(func.date(SelectionTask.created_at) == today)
        )
        return float(r.scalar() or 0.0)


async def alert_if_overcost(daily_threshold_rmb: float = 50.0) -> str | None:
    cost = await get_today_cost()
    if cost > daily_threshold_rmb:
        msg = f"[选品成本告警] 今日 LLM 成本 ¥{cost:.2f}，超过阈值 ¥{daily_threshold_rmb:.0f}"
        webhook_url = os.getenv("FEISHU_WEBHOOK_URL", "")
        if webhook_url:
            try:
                import requests
                requests.post(webhook_url, json={
                    "msg_type": "text",
                    "content": {"text": msg}
                }, timeout=5)
            except Exception:
                pass
        return msg
    return None
