"""数据清洗 — 价格标准化 + 季节/安全等级/年龄段提取"""
import re
import logging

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


