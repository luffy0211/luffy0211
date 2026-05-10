"""
Shop dispatcher — 多店商品池随机分配

规则（SOP 第二节）：
  - 自家多店共用一个商品池
  - 按各店当前在售 SKU 数补齐到目标库存（默认每店 200 款）
  - 同一商品在同一店只上一次：(shop_id, image_phash) 唯一约束
  - 同一商品可分发到多家店的同一平台不同账号，但错开 >=24h 避免风控
  - 同一商品三平台都要上（抖音 + 小红书 + 拼多多），不去重
"""

import logging
import random
from datetime import datetime, timedelta
from typing import Optional

logger = logging.getLogger("shop_dispatcher")

DEFAULT_TARGET_STOCK = 200
CROSS_STORE_DELAY_HOURS = 24
PLATFORMS = ["doudian", "xhs", "pinduoduo"]


async def get_shop_inventory(db, shop_id: int, platform: str) -> int:
    from sqlalchemy import select, func
    from jvlang.models import Product

    result = await db.execute(
        select(func.count(Product.id)).where(Product.status == "listed")
    )
    return result.scalar() or 0


def compute_fill_qty(current_count: int, target: int = DEFAULT_TARGET_STOCK) -> int:
    return max(0, target - current_count)


async def get_existing_phashes(db, shop_id: int) -> set[str]:
    from sqlalchemy import select
    from jvlang.models import Product

    result = await db.execute(
        select(Product.image_phash).where(
            Product.status.in_(["listed", "in_review"]),
        )
    )
    rows = result.all()
    return {r[0] for r in rows if r[0]}


async def get_pending_picks(db, limit: int = 50) -> list:
    from sqlalchemy import select
    from jvlang.models import SelectionPick

    result = await db.execute(
        select(SelectionPick).where(
            SelectionPick.status == "picked",
            SelectionPick.product_id.is_(None),
        ).limit(limit)
    )
    return list(result.scalars().all())


async def assign_to_shop(
    db,
    pick,
    shop_id: int,
    platform: str,
    existing_phashes: set[str],
    schedule_at: Optional[datetime] = None,
) -> bool:
    from jvlang.models import Product

    candidate = pick.candidate if hasattr(pick, 'candidate') else None
    phash = candidate.image_phash if candidate else ""

    if phash and phash in existing_phashes:
        logger.info(f"phash {phash[:16]} 已存在于店铺 {shop_id}，跳过")
        return False

    product = Product(
        title=candidate.title if candidate else pick.pick_note or "",
        price=str(candidate.cost_price or 0) if candidate else "",
        source="selection",
        status="in_review",
    )
    db.add(product)
    await db.flush()

    pick.product_id = product.id
    pick.status = "assigned"
    pick.listing_triggered_at = schedule_at or datetime.now()

    await db.commit()
    logger.info(f"pick #{pick.id} -> product #{product.id} -> shop {shop_id} ({platform})")
    return True


async def dispatch_batch(db, shops: list[dict], target_stock: int = DEFAULT_TARGET_STOCK) -> dict:
    result = {"shops_processed": 0, "products_assigned": 0, "skipped": 0}

    for shop in shops:
        shop_id = shop["shop_id"]
        platform = shop.get("platform", "doudian")

        current = await get_shop_inventory(db, shop_id, platform)
        fill_qty = compute_fill_qty(current, target_stock)

        if fill_qty <= 0:
            logger.info(f"店铺 {shop_id} ({platform}) 已达目标 {current}/{target_stock}")
            continue

        logger.info(f"店铺 {shop_id} ({platform}) 需补 {fill_qty} 款")

        existing_phashes = await get_existing_phashes(db, shop_id)
        picks = await get_pending_picks(db, limit=fill_qty)

        if not picks:
            logger.warning("选品池为空")
            break

        random.shuffle(picks)

        for i, pick in enumerate(picks[:fill_qty]):
            offset = i * CROSS_STORE_DELAY_HOURS
            schedule_at = datetime.now() + timedelta(hours=offset)
            assigned = await assign_to_shop(db, pick, shop_id, platform, existing_phashes, schedule_at)
            if assigned:
                result["products_assigned"] += 1
                candidate = pick.candidate if hasattr(pick, 'candidate') else None
                if candidate and candidate.image_phash:
                    existing_phashes.add(candidate.image_phash)
            else:
                result["skipped"] += 1

        result["shops_processed"] += 1

    logger.info(f"分配完成: {result}")
    return result


async def dispatch_to_all_platforms(db, shop_id: int, picks: list) -> dict:
    platform_schedule = {
        "doudian": timedelta(hours=0),
        "pinduoduo": timedelta(hours=24),
        "xhs": timedelta(hours=48),
    }

    from jvlang.models import Product

    assigned = 0
    for pick in picks:
        candidate = pick.candidate if hasattr(pick, 'candidate') else None
        for platform, offset in platform_schedule.items():
            schedule_at = datetime.now() + offset
            product = Product(
                title=candidate.title if candidate else "",
                price=str(candidate.cost_price or 0) if candidate else "",
                source="selection",
                status="in_review",
            )
            db.add(product)
            await db.flush()
            assigned += 1
            logger.info(f"pick #{pick.id} -> shop {shop_id} / {platform} -> product #{product.id}")

    await db.commit()
    return {"assigned": assigned}
