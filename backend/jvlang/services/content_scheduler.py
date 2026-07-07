"""
Content scheduler — 内容排期调度

规则（SOP 第三节）：
  - 每批次上架后发 10 图文 + 1 视频，3 天内按平台黄金时段分布
  - 每个时段窗口最多发 1 条，避免账号被判垃圾
  - 同一商品内容跨平台至少错开 2 小时

黄金时段（按宝妈生活节奏）：
  抖店:   07:00-09:00 / 20:00-22:00, 单店日上限 4 条
  小红书: 12:00-14:00 / 21:00-23:00, 单店日上限 4 条
  拼多多: 09:00-11:00 / 19:00-21:00, 单店日上限 3 条
  千牛:   12:00-14:00 / 16:00-18:00, 单店日上限 3 条
  视频号: 16:00-18:00 / 20:00-22:00, 单店日上限 5 条
"""
import logging
import json
import re
from datetime import datetime, timedelta
from collections.abc import Iterable
from typing import Optional

from apscheduler.triggers.date import DateTrigger

logger = logging.getLogger("content_scheduler")

GOLDEN_HOURS: dict[str, list[tuple[int, int]]] = {
    "doudian": [(7, 9), (20, 22)],
    "xhs": [(12, 14), (21, 23)],
    "pinduoduo": [(9, 11), (19, 21)],
    "qianniu": [(12, 14), (16, 18)],
    "shipinhao": [(16, 18), (20, 22)],
}

DAILY_LIMITS: dict[str, int] = {
    "doudian": 4,
    "xhs": 4,
    "pinduoduo": 3,
    "qianniu": 3,
    "shipinhao": 5,
}

CONTENT_BATCH = {"image_text": 10, "video": 1}
CROSS_PLATFORM_GAP_HOURS = 2
SUPPORTED_PLATFORMS = set(GOLDEN_HOURS)
PLATFORM_CONTENT_TYPES: dict[str, set[str]] = {
    "doudian": {"image_text"},
    "xhs": {"image_text"},
    "pinduoduo": set(),
    "qianniu": {"image_text"},
    "shipinhao": set(),
}

CONTENT_RPC_TIMEOUT_SECONDS = 900.0
XHS_PLATFORM_CODES = {"xhs", "xhs_note", "xiaohongshu"}


def _normalize_content_types(content_types: Optional[Iterable[str]]) -> set[str]:
    if content_types is None:
        return set(CONTENT_BATCH)
    return {str(t).strip() for t in content_types if str(t).strip()}


def _content_type_supported(platform: str, content_type: str) -> bool:
    return content_type in PLATFORM_CONTENT_TYPES.get(platform, set())


def _is_dry_run_result(result: dict) -> bool:
    raw = result.get("raw") if isinstance(result.get("raw"), dict) else {}
    return bool(result.get("dry_run") or raw.get("dry_run"))


def _extract_platform_content_id(result: dict) -> str:
    value = (
        result.get("platform_content_id")
        or result.get("content_id")
        or result.get("remote_id")
        or ""
    )
    if value:
        return str(value)[:200]

    url = str(result.get("url") or "")
    if not url:
        return ""
    match = re.search(r"/explore/([a-f0-9]{16,})", url)
    if match:
        return match.group(1)[:200]
    return url.rsplit("/", 1)[-1][:200]


def _platform_codes(platform: str) -> tuple[str, ...]:
    platform = (platform or "").strip().lower()
    return tuple(XHS_PLATFORM_CODES) if platform in XHS_PLATFORM_CODES else (platform,)


def _publish_capability(platform: str) -> str:
    platform = (platform or "").strip().lower()
    return "content" if platform in XHS_PLATFORM_CODES else "listing"


def _platform_matches(expected: str, actual: str) -> bool:
    expected_codes = set(_platform_codes(expected))
    actual_codes = set(_platform_codes(actual))
    return bool(expected_codes & actual_codes)


def _json_list(value) -> list:
    if isinstance(value, list):
        return value
    if not value:
        return []
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            return [p.strip() for p in value.split(";") if p.strip()]
    return []


async def _resolve_content_account(db, content, product):
    from sqlalchemy import select
    from jvlang.models import ProductListing, ShopAccount

    platform_codes = _platform_codes(content.platform)
    account = None
    if content.shop_account_id:
        account = await db.get(ShopAccount, content.shop_account_id)
        if not account or account.user_id != product.user_id:
            raise RuntimeError("图文内容绑定的店铺不存在或不属于当前用户")
        if (account.platform_code or "").strip().lower() not in platform_codes:
            raise RuntimeError(f"图文内容绑定的店铺平台不匹配: {account.platform_code}/{content.platform}")

        listing_result = await db.execute(
            select(ProductListing).where(
                ProductListing.product_id == product.id,
                ProductListing.shop_account_id == account.id,
            )
        )
        listing = listing_result.scalars().first()
        if not listing:
            raise RuntimeError("商品没有绑定该店铺的上架记录，不能发布内容")
        content.product_listing_id = listing.id
        return account, listing

    result = await db.execute(
        select(ProductListing, ShopAccount)
        .join(ShopAccount, ProductListing.shop_account_id == ShopAccount.id)
        .where(
            ProductListing.product_id == product.id,
            ShopAccount.user_id == product.user_id,
            ShopAccount.platform_code.in_(platform_codes),
        )
        .order_by(ProductListing.listed_at.desc(), ProductListing.id.desc())
    )
    row = result.first()
    if not row:
        raise RuntimeError(f"商品没有 {content.platform} 上架记录，不能发布内容")

    listing, account = row
    content.shop_account_id = account.id
    content.product_listing_id = listing.id
    await db.commit()
    return account, listing


async def _record_content_publish_result(content_id: int | None, result: dict) -> None:
    if not content_id:
        return

    from jvlang.database import async_session
    from jvlang.models import ImageTextContent, Product

    try:
        async with async_session() as db:
            content = await db.get(ImageTextContent, content_id)
            if content is None:
                logger.warning(f"ImageTextContent not found for publish result: id={content_id}")
                return

            if result.get("success"):
                if _is_dry_run_result(result):
                    content.status = "dry_run"
                    content.published_at = None
                else:
                    content.status = "published"
                    content.published_at = datetime.now()
                content.platform_content_id = _extract_platform_content_id(result)
                if (content.platform or "").strip().lower() in XHS_PLATFORM_CODES:
                    from jvlang.services.xhs_note_contract import actual_xhs_title, xhs_title_match_key

                    published_title = content.published_title or actual_xhs_title(content.title)
                    content.title = published_title
                    content.published_title = published_title
                    content.title_match_key = content.title_match_key or xhs_title_match_key(
                        published_title,
                        already_actual=True,
                    )
                content.error_msg = ""
            else:
                content.status = "failed"
                content.error_msg = str(result.get("error") or "publish failed")[:1000]
                product = await db.get(Product, content.product_id)
                from jvlang.services.failure_ledger import classify_failure, record_failure

                detail = content.error_msg or "publish failed"
                category = classify_failure(detail, default="content_publish")
                await record_failure(
                    db,
                    user_id=product.user_id if product else None,
                    task_type="content_publish",
                    platform=content.platform,
                    shop_account_id=content.shop_account_id,
                    product_id=content.product_id,
                    product_title=product.title if product else "",
                    failure_category=category,
                    failure_detail=detail,
                    high_value=category in {"agent_offline", "login_state"},
                    context={
                        "content_id": content.id,
                        "product_listing_id": content.product_listing_id,
                        "platform_content_id": content.platform_content_id,
                    },
                )

            await db.commit()
    except Exception:
        logger.exception(f"Failed to update ImageTextContent publish result: id={content_id}")


def get_golden_slots(platform: str) -> list[datetime]:
    slots = []
    now = datetime.now()
    hours = GOLDEN_HOURS.get(platform, [(9, 11)])

    for day_offset in range(3):
        day = now + timedelta(days=day_offset)
        for start_h, end_h in hours:
            slot = day.replace(hour=start_h, minute=30, second=0, microsecond=0)
            if slot > now:
                slots.append(slot)

    return slots


def distribute_content(
    platform: str,
    product_count: int,
    product_ids: Optional[list[int]] = None,
    content_types: Optional[Iterable[str]] = None,
) -> list[dict]:
    if product_count <= 0:
        return []

    slots = get_golden_slots(platform)
    daily_limit = DAILY_LIMITS.get(platform, 3)
    plans = []
    total_image_text = product_count * CONTENT_BATCH["image_text"]
    requested_types = _normalize_content_types(content_types)
    allowed_types = PLATFORM_CONTENT_TYPES.get(platform, {"image_text"}) & requested_types

    slot_idx = 0
    day_counts: dict[str, int] = {}

    for i in range(total_image_text if "image_text" in allowed_types else 0):
        while slot_idx < len(slots):
            slot = slots[slot_idx]
            day_key = slot.strftime("%Y-%m-%d")
            if day_counts.get(day_key, 0) < daily_limit:
                break
            slot_idx += 1

        if slot_idx >= len(slots):
            logger.warning(f"{platform} 槽位不足，已分配 {len(plans)} 条")
            break

        slot = slots[slot_idx]
        day_key = slot.strftime("%Y-%m-%d")
        day_counts[day_key] = day_counts.get(day_key, 0) + 1

        product_index = i % product_count
        plan = {
            "product_index": product_index,
            "scheduled_at": slot,
            "content_type": "image_text",
            "platform": platform,
        }
        if product_ids:
            plan["product_id"] = product_ids[product_index]
        plans.append(plan)
        slot_idx += 1

    # 视频：每天 1 条，放在当天第二个时段
    for day_offset in range(3 if "video" in allowed_types else 0):
        day = datetime.now() + timedelta(days=day_offset)
        evening_hours = GOLDEN_HOURS.get(platform, [(9, 11)])[-1]
        video_slot = day.replace(hour=evening_hours[0] + 1, minute=0, second=0, microsecond=0)
        if video_slot > datetime.now():
            plan = {
                "product_index": 0,
                "scheduled_at": video_slot,
                "content_type": "video",
                "platform": platform,
            }
            if product_ids:
                plan["product_id"] = product_ids[0]
            plans.append(plan)

    return plans


def stagger_cross_platform(plans: list[dict]) -> list[dict]:
    from collections import defaultdict

    by_product: dict[int, list[dict]] = defaultdict(list)
    for p in plans:
        by_product[p.get("product_id", p["product_index"])].append(p)

    for product_idx, entries in by_product.items():
        entries.sort(key=lambda x: x["scheduled_at"])
        for i in range(1, len(entries)):
            prev_time = entries[i - 1]["scheduled_at"]
            min_gap = timedelta(hours=CROSS_PLATFORM_GAP_HOURS)
            if entries[i]["scheduled_at"] - prev_time < min_gap:
                entries[i]["scheduled_at"] = prev_time + min_gap

    return plans


class ContentScheduler:
    def __init__(self):
        self.jobs: dict[str, dict] = {}

    async def schedule_batch(
        self,
        product_ids: list[int],
        platforms: Optional[list[str]] = None,
        content_types: Optional[Iterable[str]] = None,
    ) -> list[dict]:
        if not product_ids:
            return []

        if platforms is None:
            platforms = ["doudian", "xhs", "pinduoduo", "qianniu", "shipinhao"]

        all_plans = []
        for platform in platforms:
            if platform not in SUPPORTED_PLATFORMS:
                logger.warning(f"跳过不支持的平台: {platform}")
                continue
            plans = distribute_content(platform, len(product_ids), product_ids, content_types)
            all_plans.extend(plans)

        all_plans = stagger_cross_platform(all_plans)
        logger.info(f"排期完成: {len(all_plans)} 条内容待发布")
        return all_plans

    async def _publish_content_via_agent(
        self,
        content_id: int,
        expected_product_id: int,
        expected_platform: str,
        content_type: str,
        browser_mode: str,
        dry_run: bool = False,
        review_seconds: int = 0,
    ) -> dict:
        from jvlang.agent_registry import agent_registry
        from jvlang.database import async_session
        from jvlang.models import ImageTextContent, Product
        from jvlang.services.login_state_service import find_login_state, require_current_agent_login_state

        async with async_session() as db:
            content = await db.get(ImageTextContent, content_id)
            if content is None:
                return {"success": False, "error": f"ImageTextContent {content_id} 不存在"}

            product = await db.get(Product, content.product_id)
            if product is None:
                return {"success": False, "error": f"商品 {content.product_id} 不存在"}

            platform = (content.platform or "").strip().lower()
            content_type = (content_type or "").strip().lower()
            expected_platform = (expected_platform or "").strip().lower()
            if content.product_id != expected_product_id:
                return {
                    "success": False,
                    "error": (
                        f"ImageTextContent {content_id} belongs to product "
                        f"{content.product_id}, expected {expected_product_id}"
                    ),
                    "product_id": expected_product_id,
                    "platform": expected_platform,
                    "content_id": content_id,
                }
            if not _platform_matches(expected_platform, platform):
                return {
                    "success": False,
                    "error": (
                        f"ImageTextContent {content_id} belongs to platform "
                        f"{content.platform}, expected {expected_platform}"
                    ),
                    "product_id": expected_product_id,
                    "platform": expected_platform,
                    "content_id": content_id,
                }
            if not _content_type_supported(platform, content_type):
                return {
                    "success": False,
                    "unsupported": True,
                    "error": f"{platform} does not support {content_type}",
                    "product_id": product.id,
                    "platform": platform,
                    "content_type": content_type,
                }

            capability = _publish_capability(platform)
            account, listing = await _resolve_content_account(db, content, product)
            content.shop_account_id = account.id
            content.product_listing_id = listing.id
            await db.commit()
            state = await find_login_state(
                db,
                user_id=product.user_id,
                shop_account_id=account.id,
                platform_code=account.platform_code,
                capability=capability,
            )
            if state and state.login_status == "active" and state.agent_id:
                try:
                    conn = agent_registry.get(state.agent_id)
                except Exception:
                    return {
                        "success": False,
                        "error": f"Agent {state.agent_id} with login state is offline",
                        "product_id": product.id,
                        "platform": platform,
                        "content_type": content_type,
                    }
            else:
                try:
                    conn = agent_registry.get_any_for_user(product.user_id)
                except Exception:
                    return {
                        "success": False,
                        "error": "No online Agent for this user",
                        "product_id": product.id,
                        "platform": platform,
                        "content_type": content_type,
                    }
            await require_current_agent_login_state(
                db,
                user_id=product.user_id,
                shop_account_id=account.id,
                platform_code=account.platform_code,
                capability=capability,
                agent_id=conn.agent_id,
            )

            title_for_agent = content.title
            if platform in XHS_PLATFORM_CODES:
                from jvlang.services.xhs_note_contract import ensure_unique_xhs_title

                title_for_agent, title_match_key = await ensure_unique_xhs_title(
                    db,
                    user_id=product.user_id,
                    shop_account_id=account.id,
                    title=content.published_title or content.title,
                    exclude_content_id=content.id,
                )
                content.title = title_for_agent
                content.published_title = title_for_agent
                content.title_match_key = title_match_key
                content.shop_account_id = account.id
                content.product_listing_id = listing.id
                await db.commit()

            payload = {
                "platform": platform,
                "content_type": content_type,
                "title": title_for_agent,
                "content": content.body,
                "tags": _json_list(content.tags),
                "images": _json_list(content.image_urls),
                "account_name": account.account_name,
                "shop_account_id": account.id,
                "capability": capability,
                "product_id": product.id,
                "product_name": product.title or listing.sale_title or "",
                "platform_product_id": listing.platform_product_id or "",
                "product_keyword": listing.platform_product_id or listing.sale_title or product.title or "",
                "browser_mode": browser_mode,
                "dry_run": dry_run,
                "review_seconds": int(review_seconds or 0),
            }

        result = await agent_registry.call(
            conn.agent_id,
            "publish_content",
            payload,
            timeout=CONTENT_RPC_TIMEOUT_SECONDS,
        )
        return result or {"success": False, "error": "Agent 未返回发布结果"}

    async def publish_at_time(
        self,
        product_id: int,
        platform: str,
        content_type: str,
        content_id: int | None = None,
        browser_mode: str = "foreground",
        dry_run: bool = False,
        review_seconds: int = 0,
    ):
        from jvlang.services.notify_service import notify_error

        browser_mode = "hidden" if browser_mode == "hidden" else "foreground"
        platform = (platform or "").strip().lower()
        content_type = (content_type or "").strip().lower()
        logger.info(f"[{platform}] publish {content_type} product={product_id}")
        if not content_id:
            result = {
                "success": False,
                "error": "缺少 ImageTextContent 记录，排期内容发布必须通过图文内容记录执行",
                "product_id": product_id,
                "platform": platform,
                "content_type": content_type,
            }
            await _record_content_publish_result(content_id, result)
            return result

        if not _content_type_supported(platform, content_type):
            result = {
                "success": False,
                "unsupported": True,
                "error": f"{platform} does not support {content_type}",
                "product_id": product_id,
                "platform": platform,
                "content_type": content_type,
            }
            await _record_content_publish_result(content_id, result)
            return result

        try:
            result = await self._publish_content_via_agent(
                content_id,
                product_id,
                platform,
                content_type,
                browser_mode,
                dry_run,
                review_seconds,
            )
        except Exception as e:
            logger.error(f"publish failed: {e}")
            await notify_error("content_scheduler", str(e), {"product_id": product_id, "platform": platform})
            result = {"success": False, "error": str(e), "product_id": product_id, "platform": platform}

        await _record_content_publish_result(content_id, result)
        return result

    def register_jobs(self, plans: list[dict]):
        from jvlang.services.scheduler_service import scheduler

        for plan in plans:
            product_id = plan.get("product_id")
            if product_id is None:
                logger.warning(f"跳过缺少 product_id 的排期: {plan}")
                continue
            content_type = plan["content_type"]
            platform = plan["platform"]
            content_id = plan.get("content_id")
            if not content_id:
                logger.warning(f"跳过缺少 content_id 的发布任务: {platform}/{content_type}/product={product_id}")
                continue
            if not _content_type_supported(platform, content_type):
                logger.warning(f"跳过不支持的发布任务: {platform}/{content_type}/product={product_id}")
                continue

            job_id = f"content_{platform}_{product_id}_{content_type}_{plan['scheduled_at'].timestamp()}"
            scheduler.add_job(
                self.publish_at_time,
                trigger=DateTrigger(run_date=plan["scheduled_at"]),
                args=[
                    product_id,
                    platform,
                    content_type,
                    content_id,
                    plan.get("browser_mode", "foreground"),
                    bool(plan.get("dry_run", False)),
                ],
                id=job_id,
                replace_existing=True,
            )
            self.jobs[job_id] = plan

        logger.info(f"已注册 {len(plans)} 个定时发布任务")
