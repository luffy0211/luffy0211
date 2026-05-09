"""数据清洗 + 字段映射 + 去重 + 安全标提取"""
import json
import re
import logging

from jvlang.database import async_session
from jvlang.models import SelectionCandidate

logger = logging.getLogger(__name__)

SEASON_PATTERNS = {
    "夏": r"(夏|短袖|短裤|背心|夏装|夏季|薄款)",
    "冬": r"(冬|羽绒|加绒|加厚|棉服|羊绒|冬装|冬季|厚款)",
    "春": r"(春|春装|春秋|春季)",
    "秋": r"(秋|秋装|秋冬|秋季)",
}

GB31701_PATTERN = re.compile(r"GB\s*31701[-\s]?\d{4}\s*([ABC])\s*类|安全[等级类别]\s*([ABC])\s*类")

AGE_RANGE_PATTERNS = [
    (r"婴幼?儿|新生儿|0[-~]?\s*[123]\s*岁|0[-~]?\s*36\s*月", "0-3"),
    (r"小童|[345678]\s*岁|[4-7][0-9]\s*[-~]?\s*1[0-3][0-9]\s*cm", "4-8"),
    (r"大童|青少年|9\s*岁|1[01234]\s*岁|1[3-7][0-9]\s*cm", "9-14"),
]


def extract_safety_class(text: str) -> tuple:
    m = GB31701_PATTERN.search(text or "")
    if m:
        cls_val = (m.group(1) or m.group(2)).upper()
        return cls_val, True
    return "", False


def extract_season(text: str) -> str:
    text = text or ""
    for season_name, pattern in SEASON_PATTERNS.items():
        if re.search(pattern, text):
            return season_name
    return "四季"


def extract_age_range(text: str) -> str:
    text = text or ""
    for pattern, label in AGE_RANGE_PATTERNS:
        if re.search(pattern, text):
            return label
    return ""


def normalize_price(raw: str | float | None) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    cleaned = re.sub(r"[^\d.\-]", "", str(raw).replace("¥", "").strip())
    try:
        if "-" in cleaned:
            parts = cleaned.split("-")
            vals = [float(p) for p in parts if p]
            return sum(vals) / len(vals) if vals else None
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


def normalize_candidate(raw: dict, task_id: int) -> dict:
    title = str(raw.get("title", ""))
    detail_text = f"{title} {raw.get('raw_payload', '')}"
    safety_class, safety_label = extract_safety_class(detail_text)
    season = raw.get("season") or extract_season(detail_text)
    age_range = raw.get("age_range") or extract_age_range(detail_text)

    return {
        "task_id": task_id,
        "source": str(raw.get("source", "")),
        "source_item_id": str(raw.get("source_item_id", "")),
        "source_url": str(raw.get("source_url", "")),
        "source_shop_id": str(raw.get("source_shop_id", "")),
        "title": title[:500],
        "main_image_url": str(raw.get("main_image_url", "")),
        "sku_image_urls": json.dumps(raw.get("sku_image_urls", [])) if isinstance(raw.get("sku_image_urls"), list) else str(raw.get("sku_image_urls", "[]")),
        "detail_image_urls": json.dumps(raw.get("detail_image_urls", [])) if isinstance(raw.get("detail_image_urls"), list) else str(raw.get("detail_image_urls", "[]")),
        "cost_price": normalize_price(raw.get("cost_price")),
        "sale_price": normalize_price(raw.get("sale_price")),
        "estimated_price": normalize_price(raw.get("estimated_price")),
        "season": season,
        "age_range": age_range,
        "gender": str(raw.get("gender", "unisex")),
        "style": str(raw.get("style", "")),
        "material": str(raw.get("material", "")),
        "safety_class": safety_class,
        "safety_label": safety_label,
        "shop_name": str(raw.get("shop_name", "")),
        "shop_age_years": int(raw.get("shop_age_years", 0) or 0),
        "shop_fans": int(raw.get("shop_fans", 0) or 0),
        "is_factory": bool(raw.get("is_factory", False)),
        "industry_belt": str(raw.get("industry_belt", "")),
        "region": str(raw.get("region", "")),
        "sales_30d": raw.get("sales_30d"),
        "sales_7d": raw.get("sales_7d"),
        "review_count": raw.get("review_count"),
        "rating_avg": raw.get("rating_avg"),
        "associated_creators": raw.get("associated_creators"),
        "associated_videos": raw.get("associated_videos"),
        "keyword_search_index": raw.get("keyword_search_index"),
        "online_products": raw.get("online_products"),
        "raw_payload": json.dumps(raw.get("raw_payload", raw)) if isinstance(raw.get("raw_payload"), dict) else str(raw.get("raw_payload", "{}")),
    }


async def ingest_candidates(task_id: int, crawl_results: list[dict]) -> list[int]:
    """将爬虫结果清洗去重后写入 selection_candidates。返回 candidate ID 列表。"""
    # 1. 字段映射
    all_items = []
    for result in crawl_results:
        if not isinstance(result, dict):
            continue
        for item in result.get("items", []):
            if isinstance(item, dict):
                all_items.append(normalize_candidate(item, task_id))

    # 2. 完整性过滤
    filtered = []
    for item in all_items:
        if not item["title"]:
            continue
        if not item["main_image_url"]:
            continue
        if item["cost_price"] is None and item["sale_price"] is None:
            continue
        if not item["source_item_id"]:
            continue
        filtered.append(item)

    # 3. 去重（按 source + source_item_id）
    seen = set()
    deduped = []
    for item in filtered:
        key = (item["source"], item["source_item_id"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)

    # 4. 写入数据库
    async with async_session() as session:
        ids = []
        for item in deduped:
            cand = SelectionCandidate(**item)
            session.add(cand)
            await session.flush()
            ids.append(cand.id)

        from jvlang.models import SelectionTask
        task = await session.get(SelectionTask, task_id)
        if task:
            task.candidates_after_dedup = len(ids)
            task.candidates_after_filter = len(ids)
        await session.commit()
        return ids
