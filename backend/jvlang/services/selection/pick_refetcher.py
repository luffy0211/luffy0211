"""待铺货池数据补抓"""
import logging
from sqlalchemy import select
from jvlang.database import async_session
from jvlang.models import SelectionPick

logger = logging.getLogger(__name__)


async def refetch_pending_picks(limit: int = 20) -> int:
    """扫描 needs_detail_fetch=1 的 picks，触发补抓"""
    async with async_session() as session:
        result = await session.execute(
            select(SelectionPick)
            .where(SelectionPick.needs_detail_fetch.is_(True), SelectionPick.status == "picked")
            .limit(limit)
        )
        picks = result.scalars().all()
        count = 0
        for pick in picks:
            try:
                pick.status = "fetching"
                await session.commit()
                count += 1
            except Exception as e:
                logger.error(f"[pick_refetcher] pick {pick.id} failed: {e}")
        return count
