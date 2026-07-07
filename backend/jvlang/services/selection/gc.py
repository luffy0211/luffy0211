from datetime import datetime, timedelta
from jvlang.database import async_session
from sqlalchemy import text


async def gc_old_data():
    cutoff_tasks = datetime.now() - timedelta(days=90)
    cutoff_trends = (datetime.now() - timedelta(days=180)).date()
    async with async_session() as s:
        await s.execute(text("""
            DELETE FROM selection_tasks
            WHERE status IN ('done','failed','partial')
              AND created_at < :cutoff
              AND id NOT IN (SELECT DISTINCT task_id FROM selection_picks)
        """), {"cutoff": cutoff_tasks})
        await s.execute(text("""
            DELETE FROM selection_trends WHERE snapshot_date < :cutoff
        """), {"cutoff": cutoff_trends})
        await s.commit()
