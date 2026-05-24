"""
Sales monitor — 通过 Agent RPC 抓取抖店商品列表，匹配 DB 商品后写入 SalesSnapshot

刷新频率: 每日 1 次
触发逻辑: 每次刷新后检查累计 >= 100 单触发爆品/下架判定
"""
import asyncio
import logging
import os
from datetime import datetime, timedelta

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("sales_monitor")

PLATFORMS = ["doudian", "xhs", "pinduoduo"]
FETCHERS = {"doudian": True, "xhs": False, "pinduoduo": False}  # 向后兼容


async def take_snapshot(db: AsyncSession, product_id: int, platform: str):
    """单商品快照（向后兼容，当前仅 doudian 支持）"""
    if platform not in PLATFORMS:
        return None
    return {"sales_7d": 0, "sales_30d": 0, "stock": 0}


async def _fetch_doudian_products_via_agent(db, account) -> list[dict]:
    """通过 Agent RPC 调用 DoudianProductCrawler 抓取抖店商品列表"""
    from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError
    from jvlang.config import get_state_file

    state_file = get_state_file("doudian", account.account_name)
    if not os.path.exists(state_file):
        logger.warning(f"抖店 [{account.account_name}] 未登录，跳过")
        return []

    try:
        conn = agent_registry.get_any_for_user(account.user_id)
    except AgentNotConnected:
        logger.warning("Agent 未连接，跳过抖店监控")
        return []

    try:
        result = await agent_registry.call(
            conn.agent_id, "doudian_monitor",
            {"account_name": account.account_name},
            timeout=300.0,
        )
    except AgentCallError as e:
        logger.error(f"Agent RPC doudian_monitor 失败: {e}")
        return []

    if not result.get("ok"):
        logger.error(f"抖店抓取失败: {result.get('error', '未知')}")
        return []

    products = result.get("products", [])
    logger.info(f"抖店 [{account.account_name}] 抓取 {len(products)} 件商品")
    return products


async def _match_and_snapshot(db, db_products: list, doudian_products: list[dict]):
    """抖店商品标题精确匹配 DB sale_title，写入 SalesSnapshot"""
    from jvlang.models import SalesSnapshot

    today = datetime.now().strftime("%Y-%m-%d")

    title_to_product = {}
    for p in db_products:
        key = (p.sale_title or "").strip()
        if key:
            title_to_product[key] = p

    matched = 0
    for dp in doudian_products:
        dp_title = dp.get("title", "").strip()
        if not dp_title:
            continue

        product = title_to_product.get(dp_title)
        if product is None:
            continue

        snap = SalesSnapshot(
            product_id=product.id,
            platform="doudian",
            snapshot_date=today,
            sales_7d=dp.get("sales_7d", 0) or 0,
            sales_30d=dp.get("sales_30d", 0) or 0,
            stock=dp.get("stock", 0) or 0,
        )
        db.add(snap)
        matched += 1

    if matched:
        await db.commit()
    logger.info(f"抖店精确匹配: {matched}/{len(doudian_products)} 件为本系统商品，"
                f"过滤 {len(doudian_products) - matched} 件非本系统商品")
    return matched


async def take_snapshot_for_platform(db: AsyncSession, platform: str) -> dict | None:
    """拉取单平台销量快照，返回 {products_count, snapshots_count} 或 None"""
    from jvlang.models import Product, ShopAccount

    if platform != "doudian":
        return None

    result = await db.execute(
        select(Product).where(Product.status == "listed")
    )
    db_products = result.scalars().all()
    if not db_products:
        logger.info("没有 listed 状态的商品，跳过")
        return {"products_count": 0, "snapshots_count": 0}

    result = await db.execute(
        select(ShopAccount).where(ShopAccount.platform_code == "doudian")
    )
    accounts = result.scalars().all()
    if not accounts:
        logger.info("没有抖店账号，跳过")
        return {"products_count": 0, "snapshots_count": 0}

    total_checked = 0
    total_snapshots = 0
    for account in accounts:
        doudian_products = await _fetch_doudian_products_via_agent(db, account)
        if doudian_products:
            matched = await _match_and_snapshot(db, db_products, doudian_products)
            total_checked += len(doudian_products)
            total_snapshots += matched
        await asyncio.sleep(3)

    return {"products_count": total_checked, "snapshots_count": total_snapshots}


async def take_all_snapshots(db: AsyncSession) -> dict:
    total_checked = 0
    total_snapshots = 0

    for platform in PLATFORMS:
        result = await take_snapshot_for_platform(db, platform)
        if result:
            total_checked += result["products_count"]
            total_snapshots += result["snapshots_count"]

    logger.info(f"快照完成: {total_checked} 商品, {total_snapshots} 条快照")
    return {"products_count": total_checked, "snapshots_count": total_snapshots}


async def get_7day_total(db: AsyncSession, product_id: int) -> dict:
    from jvlang.models import SalesSnapshot

    seven_days_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")

    result = await db.execute(
        select(
            SalesSnapshot.platform,
            func.sum(SalesSnapshot.sales_7d).label("total"),
        )
        .where(
            SalesSnapshot.product_id == product_id,
            SalesSnapshot.snapshot_date >= seven_days_ago,
        )
        .group_by(SalesSnapshot.platform)
    )
    rows = result.all()

    platforms = {}
    total = 0
    for row in rows:
        platforms[row[0]] = row[1] or 0
        total += row[1] or 0

    return {"product_id": product_id, "total_7d": total, "platforms": platforms}


async def check_hot_products(db: AsyncSession) -> list[dict]:
    from jvlang.models import Product

    result = await db.execute(
        select(Product.id, Product.title).where(Product.status == "listed")
    )
    products = result.all()

    hot_list = []
    for row in products:
        pid, title = row[0], row[1]
        stats = await get_7day_total(db, pid)
        if stats["total_7d"] >= 100:
            hot_list.append({"product_id": pid, "title": title, **stats})

    return hot_list


async def check_delist_candidates(db: AsyncSession) -> list[dict]:
    from jvlang.models import Product

    seven_days_ago = datetime.now() - timedelta(days=7)

    result = await db.execute(
        select(Product.id, Product.title, Product.created_at).where(
            Product.status == "listed",
            Product.created_at <= seven_days_ago,
        )
    )
    products = result.all()

    delist_list = []
    for row in products:
        pid, title, created = row[0], row[1], row[2]
        stats = await get_7day_total(db, pid)
        if stats["total_7d"] < 100:
            delist_list.append({
                "product_id": pid,
                "title": title,
                "listed_at": created.isoformat() if created else None,
                **stats,
            })

    return delist_list
