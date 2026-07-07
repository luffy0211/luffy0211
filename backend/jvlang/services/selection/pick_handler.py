"""待铺货池业务逻辑"""
import json
from datetime import datetime
from sqlalchemy import select
from jvlang.database import async_session
from jvlang.models import SelectionPick, SelectionCandidate, SelectionScore, Product


async def create_pick(user_id: int, candidate_id: int, pick_note: str = "") -> dict:
    async with async_session() as session:
        candidate = await session.get(SelectionCandidate, candidate_id)
        if not candidate:
            raise ValueError("候选商品不存在")

        # 检查是否已挑过
        existing = (await session.execute(
            select(SelectionPick).where(SelectionPick.user_id == user_id, SelectionPick.candidate_id == candidate_id)
        )).scalars().first()
        if existing:
            return {"pick_id": existing.id, "candidate_id": candidate_id, "product_id": existing.product_id,
                    "status": existing.status, "needs_detail_fetch": existing.needs_detail_fetch,
                    "picked_at": existing.picked_at.isoformat() if existing.picked_at else ""}

        # 查找对应评分
        score = (await session.execute(
            select(SelectionScore).where(SelectionScore.candidate_id == candidate_id)
        )).scalars().first()

        # 创建 product 记录
        sku_urls = json.loads(candidate.sku_image_urls) if candidate.sku_image_urls else []
        product = Product(
            user_id=user_id,
            title=candidate.title or "",
            price=str(candidate.cost_price) if candidate.cost_price else "",
            sale_price=str(candidate.sale_price) if candidate.sale_price else "",
            url=candidate.source_url or "",
            style=candidate.style or "",
            season=candidate.season or "",
            material=candidate.material or "",
            safety_level=candidate.safety_class or "",
            gender=candidate.gender or "",
            main_images=candidate.main_image_url or "",
            sku_images=json.dumps(sku_urls),
            oss_image_urls=candidate.main_image_oss or candidate.main_image_url or "",
            source=candidate.source or "unknown",
            status="pending",
        )
        session.add(product)
        await session.flush()

        # 判断数据完整度
        needs_detail = (
            not candidate.sku_image_urls or candidate.sku_image_urls in ("[]", "null") or
            not candidate.detail_image_urls or candidate.detail_image_urls in ("[]", "null") or
            not candidate.material
        )

        pick = SelectionPick(
            user_id=user_id,
            task_id=candidate.task_id,
            candidate_id=candidate_id,
            score_id=score.id if score else None,
            status="picked",
            product_id=product.id,
            pick_note=pick_note,
            needs_detail_fetch=needs_detail,
        )
        session.add(pick)
        await session.commit()
        await session.refresh(pick)

        return {
            "pick_id": pick.id, "candidate_id": candidate_id, "product_id": product.id,
            "status": pick.status, "needs_detail_fetch": pick.needs_detail_fetch,
            "picked_at": pick.picked_at.isoformat() if pick.picked_at else "",
        }


async def refetch_pick_detail(pick_id: int) -> dict:
    async with async_session() as session:
        pick = await session.get(SelectionPick, pick_id)
        if not pick:
            raise ValueError("pick 不存在")
        pick.status = "fetching"
        await session.commit()
        return {"pick_id": pick_id, "status": "fetching", "estimated_seconds": 30}
