"""
Sales monitor — 每日拉取三平台销量，写入 SalesSnapshot

数据来源（SOP 第四节）：
  抖店:   Playwright 商家后台
  小红书: Playwright 商家后台
  拼多多: Playwright 商家后台

刷新频率: 每日 1 次
触发逻辑: 每次刷新后检查累计 >= 100 单触发爆品/下架判定
"""
import asyncio
import logging
import os
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("sales_monitor")

PLATFORMS = ["doudian", "xhs", "pinduoduo"]

# Module-level cache — cleared at start of each daily snapshot run
_doudian_cache: Optional[dict] = None


def invalidate_doudian_cache():
    global _doudian_cache
    _doudian_cache = None


async def _scrape_doudian_order_count(page, days: int) -> int:
    """Navigate doudian order list, set date filter, scrape total count."""
    try:
        order_link = page.locator("text=订单管理").first
        await order_link.click(timeout=10000)
        await asyncio.sleep(2)
    except Exception:
        try:
            order_link = page.locator("text=订单").first
            await order_link.click(timeout=10000)
            await asyncio.sleep(2)
        except Exception:
            logger.warning("无法找到订单管理入口")
            return 0

    date_label = f"近{days}天"
    try:
        date_trigger = page.locator("text=近").first
        await date_trigger.click(timeout=10000)
        await asyncio.sleep(1)

        option = page.locator(f"text={date_label}").first
        await option.click(timeout=10000)
        await asyncio.sleep(3)
    except Exception:
        logger.warning(f"无法选择日期筛选: {date_label}")
        return 0

    try:
        count_element = page.locator("text=共").first
        await count_element.wait_for(state="visible", timeout=10000)
        text = await count_element.text_content()
        if text:
            import re
            match = re.search(r"共\s*(\d+)\s*条", text)
            if match:
                return int(match.group(1))

        total_text = await page.text_content("body")
        if total_text:
            import re
            matches = re.findall(r"共\s*(\d+)\s*条", total_text)
            if matches:
                return int(matches[0])
        return 0
    except Exception as e:
        logger.warning(f"无法读取订单总数: {e}")
        return 0


async def _scrape_all_doudian_stores(db) -> dict:
    """Discover doudian stores from ShopAccount, launch browser once, scrape all."""
    import config
    from jvlang.models import ShopAccount
    from jvlang.utils.browser import launch_browser
    from playwright.async_api import async_playwright

    result = await db.execute(
        select(ShopAccount).where(ShopAccount.platform_code == "doudian")
    )
    accounts = result.scalars().all()

    if not accounts:
        logger.info("没有配置抖店账号，返回空数据")
        return {"sales_7d": 0, "sales_30d": 0, "stock": 0}

    async with async_playwright() as p:
        browser = await launch_browser(p, use_stealth=True)

        total_7d = 0
        total_30d = 0

        try:
            for account in accounts:
                state_file = config.get_state_file("doudian", account.account_name)
                if not os.path.exists(state_file):
                    logger.warning(f"抖店账号 [{account.account_name}] 状态文件不存在，跳过: {state_file}")
                    continue

                logger.info(f"正在抓取抖店 [{account.account_name}] 销量...")
                context = await browser.new_context(storage_state=state_file)
                page = await context.new_page()

                try:
                    await page.goto("https://fxg.jinritemai.com/", wait_until="domcontentloaded", timeout=30000)
                    await asyncio.sleep(3)

                    count_7d = await _scrape_doudian_order_count(page, 7)
                    total_7d += count_7d
                    logger.info(f"抖店 [{account.account_name}] 近7天: {count_7d} 单")

                    await asyncio.sleep(5)

                    count_30d = await _scrape_doudian_order_count(page, 30)
                    total_30d += count_30d
                    logger.info(f"抖店 [{account.account_name}] 近30天: {count_30d} 单")

                except Exception as e:
                    logger.error(f"抖店 [{account.account_name}] 抓取失败: {e}")
                finally:
                    await context.close()
                    await asyncio.sleep(5)

        finally:
            await browser.close()

    logger.info(f"抖店汇总: 7d={total_7d}, 30d={total_30d}")
    return {"sales_7d": total_7d, "sales_30d": total_30d, "stock": 0}


async def fetch_doudian_sales(product_id: int) -> dict:
    """Fetch doudian sales (Playwright-based). product_id is ignored — returns store aggregate."""
    global _doudian_cache
    if _doudian_cache is not None:
        return _doudian_cache

    from jvlang.database import async_session

    async with async_session() as db:
        _doudian_cache = await _scrape_all_doudian_stores(db)
    return _doudian_cache


async def fetch_xhs_sales(product_id: int) -> dict:
    return {"sales_7d": 0, "sales_30d": 0, "stock": 0}


async def fetch_pdd_sales(product_id: int) -> dict:
    return {"sales_7d": 0, "sales_30d": 0, "stock": 0}


FETCHERS = {
    "doudian": fetch_doudian_sales,
    "xhs": fetch_xhs_sales,
    "pinduoduo": fetch_pdd_sales,
}


async def take_snapshot(db: AsyncSession, product_id: int, platform: str) -> Optional[dict]:
    from jvlang.models import SalesSnapshot

    fetcher = FETCHERS.get(platform)
    if not fetcher:
        return None

    try:
        data = await fetcher(product_id)
        today = datetime.now().strftime("%Y-%m-%d")

        snap = SalesSnapshot(
            product_id=product_id,
            platform=platform,
            snapshot_date=today,
            sales_7d=data.get("sales_7d", 0),
            sales_30d=data.get("sales_30d", 0),
            stock=data.get("stock", 0),
        )
        db.add(snap)
        await db.commit()
        return data
    except Exception as e:
        logger.error(f"拉取销量失败 [product={product_id}, {platform}]: {e}")
        await db.rollback()
        return None


async def take_all_snapshots(db: AsyncSession) -> dict:
    from jvlang.models import Product

    invalidate_doudian_cache()

    result = await db.execute(
        select(Product.id).where(Product.status == "listed")
    )
    products = result.all()

    total = 0
    for row in products:
        pid = row[0]
        for platform in PLATFORMS:
            await take_snapshot(db, pid, platform)
            total += 1

    logger.info(f"快照完成: {len(products)} 商品 × {len(PLATFORMS)} 平台 = {total}")
    return {"products_count": len(products), "snapshots_count": total}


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
