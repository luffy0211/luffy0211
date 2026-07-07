"""Doudian image-text copy generation.

The Doudian copy system is intentionally separate from the XHS note writer:
it optimizes for shelf/search recognition and direct product-card conversion,
not long-form seeding.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

try:
    from jvlang.ai.llm_router import LLMCall, get_router
    from jvlang.utils.material_claims import safe_material_label, sanitize_cotton_claims
except ImportError:
    from ai.llm_router import LLMCall, get_router
    from utils.material_claims import safe_material_label, sanitize_cotton_claims

logger = logging.getLogger("ai.doudian_copywriter")

ABSOLUTE_WORDS = [
    "最", "第一", "顶级", "全网", "绝对", "永久", "官方", "授权", "专卖",
    "闭眼入", "无脑入", "天花板", "神器", "必备", "爆款",
]

UNVERIFIED_PROMOTION_WORDS = [
    "不闷热", "亲肤", "抗菌", "抑菌", "防螨", "不起球", "不掉色", "不缩水",
    "显瘦", "秒杀", "疯抢", "卖爆", "回头率",
]


SYSTEM_PROMPT = """你是抖店童装图文运营，目标是写适合抖音电商/抖店图文发布的商品文案。

核心目标：
- 让系统能识别品类、材质、季节、人群、场景。
- 让用户快速知道这件童装适合谁、好在哪里、怎么穿、下单前注意什么。
- 风格偏商品卡转化，不写小红书式长篇种草故事。

标题规则：
- 18-28个中文字符，核心品类词尽量前置。
- 结构优先：品类词 + 核心卖点 + 人群/场景。
- 不堆砌关键词，不用夸张词，不写虚构数据。

正文规则：
- 120-220字，分4-6行，每行短句。
- 第一行直接说明商品和适用场景。
- 必须覆盖：材质/面料、季节或场景、尺码/颜色提示、下单理由或注意事项。
- 使用真实商品字段，不编造克重、检测、销量、返单、工厂故事。
- 不诱导私下交易，不使用绝对化/官方授权类表述。

标签规则：
- 4-6个标签，偏搜索词：品类、季节、材质、场景、人群。

只输出 JSON：
{"title":"...","content":"...","tags":["#..."],"pinned_comment":"","quality_reasons":["..."]}"""


def _text(value: Any) -> str:
    return str(value or "").strip()


def _first_token(value: str) -> str:
    return re.split(r"[;；,，、/\s]+", _text(value))[0].strip()


def _category(product: dict[str, Any]) -> str:
    text = " ".join([
        _text(product.get("name")),
        _text(product.get("category")),
        _text(product.get("style")),
    ])
    candidates = [
        "背带短裤", "短袖套装", "条纹套装", "运动套装", "背带裤", "连衣裙", "公主裙",
        "防晒衣", "防晒外套", "套装", "T恤", "短裤", "卫衣", "外套", "裤子", "裙子", "童装",
    ]
    for word in candidates:
        if word in text:
            return "儿童" + word if not word.startswith("儿童") and word != "童装" else word
    return "儿童套装"


def _material(product: dict[str, Any]) -> str:
    return safe_material_label(product.get("material"), product.get("fabric"))


def _sanitize_material_claims(value: str, product: dict[str, Any]) -> str:
    cleaned, _ = sanitize_cotton_claims(
        value,
        material=product.get("material"),
        fabric=product.get("fabric"),
    )
    return cleaned


def _season(product: dict[str, Any]) -> str:
    raw = _text(product.get("season"))
    if raw:
        return raw
    name = _text(product.get("name"))
    if any(x in name for x in ("夏", "短袖", "短裤", "防晒")):
        return "夏季"
    if any(x in name for x in ("秋", "卫衣", "长袖")):
        return "秋季"
    if any(x in name for x in ("冬", "加绒", "棉服")):
        return "秋冬"
    return "日常"


def _scene(product: dict[str, Any]) -> str:
    text = " ".join([_text(product.get("name")), _text(product.get("style")), _text(product.get("season"))])
    if any(x in text for x in ("运动", "速干", "短裤")):
        return "幼儿园活动、户外玩耍"
    if any(x in text for x in ("裙", "公主", "碎花")):
        return "出门拍照、周末穿搭"
    if any(x in text for x in ("卫衣", "加绒", "外套")):
        return "上学、日常出门"
    return "幼儿园、日常出门"


def _clean_title(title: str, product: dict[str, Any]) -> str:
    category = _category(product)
    title = re.sub(r"[!！。；;，,]+", " ", _text(title))
    for word in ABSOLUTE_WORDS + UNVERIFIED_PROMOTION_WORDS:
        title = title.replace(word, "")
    title = _sanitize_material_claims(title, product)
    title = re.sub(r"\s+", " ", title).strip()
    if category not in title:
        title = f"{category} {title}".strip()
    if len(title) > 28:
        title = title[:28].rstrip()
    if len(title) < 18:
        title = _fallback_title(product)
    return title


def _clean_content(content: str, product: dict[str, Any]) -> str:
    content = _text(content)
    for word in ABSOLUTE_WORDS:
        content = content.replace(word, "")
    if any(word in content for word in UNVERIFIED_PROMOTION_WORDS):
        return _fallback_content(product)
    content = _sanitize_material_claims(content, product)
    content = re.sub(r"\d+\s*(g|克|次返单|万单)", "", content, flags=re.I)
    content = re.sub(r"\n{3,}", "\n\n", content)
    content = content.strip()
    if not 100 <= len(content) <= 240:
        return _fallback_content(product)
    return content


def _fallback_title(product: dict[str, Any]) -> str:
    category = _category(product)
    material = _first_token(_material(product))
    season = _season(product)
    scene = _scene(product).split("、")[0]
    title = f"{category} {material}{season}{scene}日常穿搭"
    if len(title) < 18:
        title = f"{title}出门"
    return title.strip()[:28]


def _match_line(category: str) -> str:
    if any(word in category for word in ("连衣裙", "裙")):
        return "一件式穿搭省时间，搭配凉鞋、小白鞋都比较直接。"
    if any(word in category for word in ("防晒衣", "外套", "卫衣")):
        return "外搭短袖、背心或薄裤都可以，颜色和版型看详情图。"
    if any(word in category for word in ("套装", "背带")):
        return "上下装搭在一起省心，搭配运动鞋或凉鞋都比较顺手。"
    return "版型偏日常活动场景，搭配现有鞋裤都比较直接。"


def _fallback_content(product: dict[str, Any]) -> str:
    category = _category(product)
    material = _material(product)
    season = _season(product)
    scene = _scene(product)
    color = _first_token(_text(product.get("color")))
    sizes = _text(product.get("sizes"))
    lines = [
        f"这款{category}适合{scene}，{season}穿比较实用。",
        f"面料信息是{material}，页面重点看材质、版型和细节图。",
        _match_line(category),
    ]
    if sizes:
        lines.append(f"尺码段：{sizes}，下单前先按身高体重选。")
    if color:
        lines.append(f"颜色可先看{color}，实际可选颜色以详情页为准。")
    lines.append("图文里挂的是同款商品，颜色尺码按详情页为准。")
    return "\n".join(lines)


def _tags(product: dict[str, Any], raw_tags: Any = None) -> list[str]:
    tags: list[str] = []
    if isinstance(raw_tags, list):
        tags.extend(_text(t) for t in raw_tags)
    category = _category(product).replace("儿童", "")
    additions = [
        f"#{category}",
        f"#{_season(product)}童装",
        f"#{_first_token(_material(product))}",
        "#幼儿园穿搭",
        "#童装上新",
    ]
    for tag in additions:
        if tag and tag not in tags:
            tags.append(tag)
    cleaned = []
    for tag in tags:
        tag = _text(tag)
        if not tag:
            continue
        tag = _sanitize_material_claims(tag, product)
        if not tag.startswith("#"):
            tag = f"#{tag}"
        tag = re.sub(r"\s+", "", tag)[:12]
        if tag not in cleaned:
            cleaned.append(tag)
    return cleaned[:6]


def _score(title: str, content: str, tags: list[str]) -> tuple[int, list[str]]:
    score = 100
    reasons: list[str] = []
    if not 18 <= len(title) <= 28:
        score -= 12
        reasons.append("标题长度需要保持在抖店图文适合区间")
    if not 100 <= len(content) <= 240:
        score -= 12
        reasons.append("正文长度需要更偏短平快")
    if len(tags) < 4:
        score -= 8
        reasons.append("标签搜索覆盖不足")
    if any(word in title + content for word in ABSOLUTE_WORDS + UNVERIFIED_PROMOTION_WORDS):
        score -= 18
        reasons.append("存在抖音电商不建议使用的夸大或身份类词")
    if "\n" not in content:
        score -= 6
        reasons.append("正文需要分行便于移动端阅读")
    return max(0, score), reasons or ["通过抖店图文基础检查"]


def _normalize_note(product: dict[str, Any], raw: dict[str, Any]) -> dict[str, Any]:
    title = _clean_title(_text(raw.get("title")), product)
    content = _clean_content(_text(raw.get("content")), product)
    tags = _tags(product, raw.get("tags"))
    score, reasons = _score(title, content, tags)
    facts_used = [
        fact for fact in (
            _category(product),
            _material(product),
            _season(product),
            _text(product.get("sizes")),
            _text(product.get("color")),
        )
        if fact
    ][:6]
    return {
        "title": title,
        "content": content,
        "tags": tags,
        "pinned_comment": "",
        "title_candidates": [title, _fallback_title(product)],
        "facts_used": facts_used,
        "quality_score": score,
        "quality_reasons": reasons,
    }


def generate_doudian_copy_sync(product: dict[str, Any]) -> dict[str, Any]:
    return _normalize_note(
        product,
        {
            "title": _fallback_title(product),
            "content": _fallback_content(product),
            "tags": _tags(product),
        },
    )


async def generate_doudian_copy(product: dict[str, Any]) -> dict[str, Any]:
    user_prompt = f"""请为这个童装商品生成抖店图文文案。

商品信息：
{json.dumps(product, ensure_ascii=False, indent=2)}

要求：
- 标题前半段必须出现明确品类词。
- 正文不要超过220字，不写小红书口吻，不写置顶评论。
- 必须使用商品真实字段，不编造克重、销量、返单、工厂、检测报告。
- 如果材质字段是“其他材质(100%)”，这里的 100% 不代表 100% 棉；即使面料字段是“棉”，也只能写“棉类面料”，禁止写“纯棉/100%棉”。
- 如果材质是 100% 棉，只能写“100%棉/纯棉”，不要写“100%棉最舒服”等绝对表达。
"""
    try:
        result, usage = await get_router().call(
            LLMCall(
                role="copywriter",
                system=SYSTEM_PROMPT,
                user=user_prompt,
                schema={"type": "json_object"},
            )
        )
        logger.info(
            "[DoudianCopywriter] model=%s %s+%s tokens cost=%s",
            usage.model,
            usage.input_tokens,
            usage.output_tokens,
            usage.cost_rmb,
        )
        if result.get("_error"):
            logger.warning("[DoudianCopywriter] LLM unavailable: %s", result.get("_error"))
            return generate_doudian_copy_sync(product)
        return _normalize_note(product, result)
    except Exception:
        logger.exception("[DoudianCopywriter] fallback to deterministic copy")
        return generate_doudian_copy_sync(product)
