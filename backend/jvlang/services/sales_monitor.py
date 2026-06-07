"""
Sales monitor — 通过 Agent RPC 抓取抖店商品列表，匹配 DB 商品后写入 SalesSnapshot

刷新频率: 每日 1 次
触发逻辑: 每次刷新后检查累计 >= 100 单触发爆品/下架判定
"""
import asyncio
import logging
import unicodedata
from datetime import datetime, timedelta

from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("sales_monitor")

PLATFORMS = ["doudian", "xhs", "pinduoduo", "qianniu", "shipinhao"]
FETCHERS = {"doudian": True, "xhs": True, "qianniu": True, "shipinhao": True, "pinduoduo": True}


async def take_snapshot(db: AsyncSession, product_id: int, platform: str):
    """单商品快照（向后兼容，当前仅 doudian 支持）"""
    if platform not in PLATFORMS:
        return None
    return {"sales_7d": 0, "sales_30d": 0, "stock": 0}


_RPC_METHOD = {"doudian": "doudian_monitor", "xhs": "xhs_monitor", "qianniu": "qianniu_monitor", "shipinhao": "shipinhao_monitor", "pinduoduo": "pinduoduo_monitor"}
_PLATFORM_LABEL = {"doudian": "抖店", "xhs": "小红书", "qianniu": "千牛", "shipinhao": "视频号", "pinduoduo": "拼多多"}
_ACCOUNT_PLATFORM_ALIASES = {
    "xhs": ("xhs", "xhs_note", "xiaohongshu"),
}


def _account_platform_codes(platform: str) -> tuple[str, ...]:
    return _ACCOUNT_PLATFORM_ALIASES.get(platform, (platform,))


def _monitor_product_debug_sample(products: list[dict], account_id: int) -> list[dict]:
    sample = []
    for item in products[:10]:
        sample.append({
            "account_id": account_id,
            "product_id": str(item.get("product_id") or "").strip(),
            "title": str(item.get("title") or "").strip(),
            "sales_7d": item.get("sales_7d", 0) or 0,
            "sales_30d": item.get("sales_30d", 0) or 0,
            "stock": item.get("stock", 0) or 0,
        })
    return sample


def _listing_debug_sample(listings: list) -> list[dict]:
    sample = []
    for listing in listings[:10]:
        sample.append({
            "listing_id": listing.id,
            "product_id": listing.product_id,
            "shop_account_id": listing.shop_account_id,
            "platform_product_id": (listing.platform_product_id or "").strip(),
            "sale_title": (listing.sale_title or "").strip(),
        })
    return sample


def _normalize_match_title(title: str) -> str:
    normalized = unicodedata.normalize("NFKC", title or "")
    return "".join(normalized.split()).lower()


async def _fetch_products_via_agent(
    db,
    account,
    platform: str,
    browser_mode: str = "foreground",
) -> list[dict]:
    """通过 Agent RPC 抓取平台商品列表"""
    from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError
    from jvlang.services.failure_ledger import record_failure

    label = _PLATFORM_LABEL.get(platform, platform)
    rpc_method = _RPC_METHOD.get(platform)

    try:
        conn = agent_registry.get_any_for_user(account.user_id)
    except AgentNotConnected:
        logger.warning(f"Agent 未连接，跳过{label}监控")
        await record_failure(
            db,
            user_id=account.user_id,
            task_type="sales_monitor",
            platform=platform,
            shop_account_id=account.id,
            shop_account_name=account.account_name,
            failure_category="agent_offline",
            failure_detail=f"{label}监控 Agent 未连接",
            high_value=True,
            context={"rpc_method": rpc_method, "browser_mode": browser_mode},
        )
        return []

    try:
        from jvlang.services.login_state_service import require_current_agent_login_state

        await require_current_agent_login_state(
            db,
            user_id=account.user_id,
            shop_account_id=account.id,
            platform_code=account.platform_code,
            capability="listing",
            agent_id=conn.agent_id,
        )
        result = await agent_registry.call(
            conn.agent_id, rpc_method,
            {
                "account_name": account.account_name,
                "shop_account_id": account.id,
                "capability": "listing",
                "browser_mode": "hidden" if browser_mode == "hidden" else "foreground",
                "auto_login": browser_mode != "hidden",
            },
            timeout=300.0,
        )
    except AgentCallError as e:
        logger.error(f"Agent RPC {rpc_method} 失败: {e}")
        await record_failure(
            db,
            user_id=account.user_id,
            task_type="sales_monitor",
            platform=platform,
            shop_account_id=account.id,
            shop_account_name=account.account_name,
            failure_detail=str(e),
            context={"rpc_method": rpc_method, "browser_mode": browser_mode},
        )
        return []
    except RuntimeError as e:
        logger.warning(f"{label} [{account.account_name}] 登录态不可用: {e}")
        await record_failure(
            db,
            user_id=account.user_id,
            task_type="sales_monitor",
            platform=platform,
            shop_account_id=account.id,
            shop_account_name=account.account_name,
            failure_category="login_state",
            failure_detail=str(e),
            high_value=True,
            context={"rpc_method": rpc_method, "browser_mode": browser_mode},
        )
        return []

    if not result.get("ok"):
        logger.error(f"{label}抓取失败: {result.get('error', '未知')}")
        return []

    products = result.get("products", [])
    logger.info(f"{label} [{account.account_name}] 抓取 {len(products)} 件商品")
    return products

# 向后兼容别名
async def _fetch_doudian_products_via_agent(db, account):
    return await _fetch_products_via_agent(db, account, "doudian")


async def _match_and_snapshot(db, listings: list, products: list[dict], account_id: int, platform: str = "doudian"):
    """按 platform_product_id 优先匹配 + 上架标题兜底，写入 SalesSnapshot"""
    from jvlang.models import SalesSnapshot

    today = datetime.now().strftime("%Y-%m-%d")

    pid_by_platform_id = {}
    listings_by_title = {}
    for listing in listings:
        ppid = (listing.platform_product_id or "").strip()
        if ppid:
            pid_by_platform_id[ppid] = listing
        key = (listing.sale_title or "").strip()
        if key:
            listings_by_title.setdefault(_normalize_match_title(key), []).append(listing)

    listing_product_ids = list({listing.product_id for listing in listings})
    listing_ids = [listing.id for listing in listings]
    existing_by_pid = {}
    existing_by_listing_id = {}
    if listing_product_ids:
        existing_result = await db.execute(
            select(SalesSnapshot).where(
                or_(
                    SalesSnapshot.product_listing_id.in_(listing_ids),
                    SalesSnapshot.product_id.in_(listing_product_ids),
                ),
                SalesSnapshot.platform == platform,
                SalesSnapshot.snapshot_date == today,
            )
        )
        existing_rows = existing_result.scalars().all()
        existing_by_listing_id = {snap.product_listing_id: snap for snap in existing_rows if snap.product_listing_id}
        existing_by_pid = {snap.product_id: snap for snap in existing_rows if not snap.product_listing_id}

    matched, matched_by_id, matched_by_title = 0, 0, 0
    seen_listing_ids: set[int] = set()
    for dp in products:
        dp_pid = dp.get("product_id", "").strip()
        dp_title = dp.get("title", "").strip()

        listing = None
        if dp_pid and dp_pid in pid_by_platform_id:
            listing = pid_by_platform_id[dp_pid]
            matched_by_id += 1
        elif dp_title:
            title_key = _normalize_match_title(dp_title)
            if title_key in listings_by_title and len(listings_by_title[title_key]) == 1:
                listing = listings_by_title[title_key][0]
                matched_by_title += 1

        if listing is None:
            continue
        if listing.id in seen_listing_ids:
            continue
        seen_listing_ids.add(listing.id)

        snap = existing_by_listing_id.get(listing.id) or existing_by_pid.get(listing.product_id)
        if snap is None:
            snap = SalesSnapshot(
                product_id=listing.product_id,
                shop_account_id=listing.shop_account_id,
                product_listing_id=listing.id,
                platform=platform,
                snapshot_date=today,
            )
            db.add(snap)
            existing_by_listing_id[listing.id] = snap
        snap.product_id = listing.product_id
        snap.shop_account_id = listing.shop_account_id
        snap.product_listing_id = listing.id
        snap.sales_7d = dp.get("sales_7d", 0) or 0
        snap.sales_30d = dp.get("sales_30d", 0) or 0
        snap.stock = dp.get("stock", 0) or 0
        matched += 1

    if matched:
        await db.commit()
    logger.info(f"[{platform}] [{account_id}] 匹配: {matched}/{len(products)} 件 (ID: {matched_by_id}, 标题: {matched_by_title}), "
                f"过滤 {len(products) - matched} 件非本系统商品")
    return matched


async def take_snapshot_for_platform(
    db: AsyncSession,
    platform: str,
    browser_mode: str = "foreground",
    user_id: int | None = None,
) -> dict | None:
    """拉取单平台销量快照，返回 {products_count, snapshots_count} 或 None"""
    from jvlang.models import Product, ProductListing, ProductListingMonitorIgnore, ShopAccount

    if platform not in ("doudian", "xhs", "qianniu", "shipinhao", "pinduoduo"):
        return None

    account_codes = _account_platform_codes(platform)
    account_query = select(ShopAccount).where(ShopAccount.platform_code.in_(account_codes))
    if user_id is not None:
        account_query = account_query.where(ShopAccount.user_id == user_id)
    result = await db.execute(account_query)
    accounts = result.scalars().all()
    if not accounts:
        logger.info(f"没有{_PLATFORM_LABEL.get(platform, platform)}账号，跳过")
        return {
            "products_count": 0,
            "snapshots_count": 0,
            "accounts_count": 0,
            "listings_count": 0,
            "skipped_reason": "no_accounts",
        }

    account_ids = [account.id for account in accounts]
    listing_query = (
        select(ProductListing)
        .join(Product)
        .where(
            Product.status.in_(["listed", "hot", "delisted"]),
            ProductListing.shop_account_id.in_(account_ids),
        )
    )
    if user_id is not None:
        listing_query = listing_query.where(Product.user_id == user_id)
    result = await db.execute(listing_query)
    all_listings = result.scalars().all()
    ignored_listing_ids: set[int] = set()
    if all_listings:
        ignored_rows = (
            await db.execute(
                select(ProductListingMonitorIgnore.product_listing_id).where(
                    ProductListingMonitorIgnore.product_listing_id.in_([listing.id for listing in all_listings]),
                    ProductListingMonitorIgnore.platform == platform,
                )
            )
        ).scalars().all()
        ignored_listing_ids = set(ignored_rows)
        all_listings = [listing for listing in all_listings if listing.id not in ignored_listing_ids]
    if not all_listings:
        logger.info(f"没有{_PLATFORM_LABEL.get(platform, platform)} ProductListing 记录，跳过")
        return {
            "products_count": 0,
            "snapshots_count": 0,
            "accounts_count": len(accounts),
            "listings_count": 0,
            "ignored_listings_count": len(ignored_listing_ids),
            "skipped_reason": "no_listings",
        }

    total_checked = 0
    total_snapshots = 0
    product_debug_samples = []
    for account in accounts:
        products = await _fetch_products_via_agent(db, account, platform, browser_mode)
        if products:
            if len(product_debug_samples) < 10:
                product_debug_samples.extend(
                    _monitor_product_debug_sample(products, account.id)[:10 - len(product_debug_samples)]
                )
            account_listings = [listing for listing in all_listings if listing.shop_account_id == account.id]
            if not account_listings:
                logger.info(f"[{platform}] [{account.id}] 没有本账号 ProductListing，跳过匹配")
                await asyncio.sleep(3)
                continue
            matched = await _match_and_snapshot(db, account_listings, products, account.id, platform)
            total_checked += len(products)
            total_snapshots += matched
        await asyncio.sleep(3)

    await db.commit()
    result = {
        "products_count": total_checked,
        "snapshots_count": total_snapshots,
        "accounts_count": len(accounts),
        "listings_count": len(all_listings),
        "ignored_listings_count": len(ignored_listing_ids),
        "unmatched_listings_count": max(0, len(all_listings) - total_snapshots),
    }
    if total_checked == 0:
        result["skipped_reason"] = "rpc_no_products"
    elif total_snapshots == 0:
        result["skipped_reason"] = "no_matches"
        result["match_debug"] = {
            "products_sample": product_debug_samples,
            "listings_sample": _listing_debug_sample(all_listings),
        }
    return result


async def take_all_snapshots(
    db: AsyncSession,
    browser_mode: str = "foreground",
    user_id: int | None = None,
) -> dict:
    total_checked = 0
    total_snapshots = 0

    for platform in PLATFORMS:
        result = await take_snapshot_for_platform(db, platform, browser_mode, user_id=user_id)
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


async def _get_sale_title(db: AsyncSession, product_id: int) -> str | None:
    """获取商品最新一条 listing 的 sale_title"""
    from jvlang.models import ProductListing
    result = await db.execute(
        select(ProductListing.sale_title)
        .where(ProductListing.product_id == product_id)
        .order_by(ProductListing.listed_at.desc())
        .limit(1)
    )
    row = result.first()
    return row[0] if row else None


async def check_hot_products(
    db: AsyncSession,
    user_id: int | None = None,
    include_existing_hot: bool = True,
) -> list[dict]:
    from jvlang.models import Product, ProductListing

    statuses = ["listed", "hot"] if include_existing_hot else ["listed"]
    query = (
        select(Product.id, Product.title)
        .join(ProductListing, Product.id == ProductListing.product_id)
        .where(Product.status.in_(statuses))
        .distinct()
    )
    if user_id is not None:
        query = query.where(Product.user_id == user_id)
    result = await db.execute(query)
    products = result.all()

    hot_list = []
    for row in products:
        pid, title = row[0], row[1]
        stats = await get_7day_total(db, pid)
        if stats["total_7d"] >= 100:
            sale_title = await _get_sale_title(db, pid)
            hot_list.append({"product_id": pid, "title": sale_title or title, **stats})

    return hot_list


async def check_delist_candidates(db: AsyncSession, user_id: int | None = None) -> list[dict]:
    from jvlang.models import Product, ProductListing

    seven_days_ago = datetime.now() - timedelta(days=7)

    earliest = (
        select(
            ProductListing.product_id,
            func.min(ProductListing.listed_at).label("earliest_listed"),
        )
        .where(ProductListing.listed_at <= seven_days_ago)
        .group_by(ProductListing.product_id)
        .subquery()
    )

    query = (
        select(Product.id, Product.title, earliest.c.earliest_listed)
        .join(earliest, Product.id == earliest.c.product_id)
        .where(Product.status == "listed")
    )
    if user_id is not None:
        query = query.where(Product.user_id == user_id)
    result = await db.execute(query)
    products = result.all()

    delist_list = []
    for row in products:
        pid, title, listed_at = row[0], row[1], row[2]
        stats = await get_7day_total(db, pid)
        if stats["total_7d"] < 100:
            sale_title = await _get_sale_title(db, pid)
            delist_list.append({
                "product_id": pid,
                "title": sale_title or title,
                "listed_at": listed_at.isoformat() if listed_at else None,
                **stats,
            })

    return delist_list


async def get_monitored_products(db: AsyncSession, user_id: int | None = None) -> list[dict]:
    """返回所有监控中的商品（status=listed/hot），按商品聚合多平台上架记录。"""
    from jvlang.models import Product, ProductListing, ShopAccount

    query = (
        select(
            Product.id,
            Product.title,
            ProductListing.sale_title,
            ProductListing.listed_at,
            ProductListing.platform_product_id,
            ProductListing.id.label("listing_id"),
            ProductListing.shop_account_id,
            ProductListing.sale_price,
            ShopAccount.platform_code,
            ShopAccount.account_name,
            ShopAccount.external_shop_name,
        )
        .join(ProductListing, Product.id == ProductListing.product_id)
        .join(ShopAccount, ProductListing.shop_account_id == ShopAccount.id)
        .where(Product.status.in_(["listed", "hot"]))
        .order_by(ProductListing.listed_at.desc())
    )
    if user_id is not None:
        query = query.where(Product.user_id == user_id, ShopAccount.user_id == user_id)
    result = await db.execute(query)
    rows = result.all()

    products_by_id: dict[int, dict] = {}
    for row in rows:
        pid = row[0]
        listed_at = row[3].isoformat() if row[3] else None
        platform_code = row[8] or ""
        listing = {
            "listing_id": row[5],
            "shop_account_id": row[6],
            "platform": platform_code,
            "platform_label": _PLATFORM_LABEL.get(platform_code, platform_code or "未知平台"),
            "account_name": row[9] or "",
            "shop_name": row[10] or row[9] or "",
            "sale_title": row[2] or row[1],
            "sale_price": row[7] or "",
            "platform_product_id": row[4] or "",
            "listed_at": listed_at,
        }
        if pid not in products_by_id:
            products_by_id[pid] = {
                "product_id": pid,
                "title": row[1],
                "sale_title": row[2] or row[1],
                "listed_at": listed_at,
                "platform_product_id": row[4] or "",
                "listing_platforms": [],
                "listing_count": 0,
            }
        products_by_id[pid]["listing_platforms"].append(listing)
        products_by_id[pid]["listing_count"] += 1

    return list(products_by_id.values())


async def remove_from_monitoring(
    db: AsyncSession,
    product_id: int,
    user_id: int | None = None,
) -> bool:
    """从监控中移除商品（状态改回 pending）"""
    from jvlang.models import Product

    query = select(Product).where(Product.id == product_id)
    if user_id is not None:
        query = query.where(Product.user_id == user_id)
    result = await db.execute(query)
    product = result.scalar_one_or_none()
    if not product or product.status not in ("listed", "hot"):
        return False

    product.status = "pending"
    await db.commit()
    return True
