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
    "doudian": {"image_text", "video"},
    "xhs": {"image_text"},
    "pinduoduo": {"image_text"},
    "qianniu": {"image_text"},
    "shipinhao": {"image_text"},
}


def _normalize_content_types(content_types: Optional[Iterable[str]]) -> set[str]:
    if content_types is None:
        return set(CONTENT_BATCH)
    return {str(t).strip() for t in content_types if str(t).strip()}


def _content_type_supported(platform: str, content_type: str) -> bool:
    return content_type in PLATFORM_CONTENT_TYPES.get(platform, set())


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


async def _record_content_publish_result(content_id: int | None, result: dict) -> None:
    if not content_id:
        return

    from jvlang.database import async_session
    from jvlang.models import ImageTextContent

    try:
        async with async_session() as db:
            content = await db.get(ImageTextContent, content_id)
            if content is None:
                logger.warning(f"ImageTextContent not found for publish result: id={content_id}")
                return

            if result.get("success"):
                content.status = "published"
                content.published_at = datetime.now()
                content.platform_content_id = _extract_platform_content_id(result)
                content.error_msg = ""
            else:
                content.status = "failed"
                content.error_msg = str(result.get("error") or "publish failed")[:1000]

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

    async def publish_at_time(
        self,
        product_id: int,
        platform: str,
        content_type: str,
        content_id: int | None = None,
        browser_mode: str = "foreground",
    ):
        from jvlang.services.notify_service import notify_error

        browser_mode = "hidden" if browser_mode == "hidden" else "foreground"
        logger.info(f"[{platform}] publish {content_type} product={product_id}")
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
            if platform == "xhs":
                from jvlang.uploader.xhs_note_publisher import publish_note
                result = await publish_note({"product_id": product_id, "content_type": content_type})
            elif platform == "doudian":
                from jvlang.services.content_publisher import publish_doudian_content
                result = await publish_doudian_content(product_id, content_type, browser_mode=browser_mode)
            elif platform == "pinduoduo":
                from jvlang.services.content_publisher import publish_pinduoduo_content
                result = await publish_pinduoduo_content(product_id, content_type, browser_mode=browser_mode)
            elif platform == "qianniu":
                from jvlang.uploader.qianniu_image_text_publisher import publish_image_text
                result = await publish_image_text(product_id)
            elif platform == "shipinhao":
                from jvlang.uploader.shipinhao_image_text_publisher import publish_image_text
                result = await publish_image_text(product_id)
            else:
                raise ValueError(f"unsupported platform: {platform}")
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
            if not _content_type_supported(platform, content_type):
                logger.warning(f"跳过不支持的发布任务: {platform}/{content_type}/product={product_id}")
                continue

            job_id = f"content_{platform}_{product_id}_{content_type}_{plan['scheduled_at'].timestamp()}"
            scheduler.add_job(
                self.publish_at_time,
                trigger=DateTrigger(run_date=plan["scheduled_at"]),
                args=[product_id, platform, content_type, content_id, plan.get("browser_mode", "foreground")],
                id=job_id,
                replace_existing=True,
            )
            self.jobs[job_id] = plan

        logger.info(f"已注册 {len(plans)} 个定时发布任务")
