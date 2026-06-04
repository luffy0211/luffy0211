"""Qianniu/Taobao image-text copy generation.

Qianniu content should read like Taobao shopping content: searchable, directly
related to the linked item, and practical for buyers. It is separate from XHS
seeding copy and Doudian's shorter product-card copy.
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

logger = logging.getLogger("ai.qianniu_copywriter")

ABSOLUTE_WORDS = [
    "最", "第一", "顶级", "全网", "绝对", "永久", "官方", "授权", "专卖",
    "闭眼入", "无脑入", "天花板", "神器", "必备", "爆款", "秒杀", "疯抢",
]

UNVERIFIED_PROMOTION_WORDS = [
    "抗菌", "抑菌", "防螨", "不起球", "不掉色", "不缩水", "显瘦", "卖爆",
    "回头率", "检测报告", "A类认证", "工厂直供", "透气", "柔软", "亲肤",
]


SYSTEM_PROMPT = """你是淘宝/千牛童装图文内容运营，目标是写适合千牛内容中心/淘宝逛逛图文的商品内容。

核心目标：
- 内容必须和挂载商品强相关，让买家一眼知道这是什么、适合什么场景、下单前看什么。
- 风格偏淘宝商品说明 + 轻种草，不写小红书式情绪化长文，也不写抖店式极短商品卡。
- 只使用商品真实字段，不编造检测、销量、返单、工厂、认证、功效。

标题规则：
- 16-30个中文字符，品类词尽量前置。
- 结构优先：品类词 + 材质/季节/版型 + 人群/场景。
- 不使用夸张词、绝对化词、官方授权类词。

正文规则：
- 140-260字，4-6行短句。
- 第一行说明商品和适合场景。
- 覆盖：面料/材质、季节/场景、尺码/颜色、搭配建议、下单注意。
- 语气要像淘宝商品内容，清楚、可比对、可下单，不要讲虚构故事。

标签规则：
- 4-6个标签，偏淘宝搜索词：品类、季节、材质、人群、场景。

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


def _audience(product: dict[str, Any]) -> str:
    gender = _text(product.get("gender"))
    if "女" in gender:
        return "女童"
    if "男" in gender:
        return "男童"
    name = _text(product.get("name"))
    if "女" in name or "公主" in name or "裙" in name:
        return "女童"
    if "男" in name:
        return "男童"
    return "儿童"


def _scene(product: dict[str, Any]) -> str:
    text = " ".join([_text(product.get("name")), _text(product.get("style")), _text(product.get("season"))])
    if any(x in text for x in ("运动", "速干", "短裤")):
        return "幼儿园活动、户外玩耍"
    if any(x in text for x in ("裙", "公主", "碎花")):
        return "周末出门、拍照穿搭"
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
    if len(title) > 30:
        title = title[:30].rstrip()
    if len(title) < 16:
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
    if "\n" not in content:
        return _fallback_content(product)
    if not 120 <= len(content) <= 260:
        return _fallback_content(product)
    return content


def _fallback_title(product: dict[str, Any]) -> str:
    category = _category(product)
    material = _first_token(_material(product))
    season = _season(product)
    audience = _audience(product)
    scene = _scene(product).split("、")[0]
    return f"{category} {material}{season}{audience}{scene}".strip()[:30]


def _structure_line(category: str) -> str:
    if any(word in category for word in ("套装", "背带")):
        return "上衣和下装搭在一起省心，早上出门不用再单独配一套。"
    if any(word in category for word in ("连衣裙", "裙")):
        return "一件式穿搭比较省时间，外面加薄外套也能应对早晚温差。"
    if any(word in category for word in ("防晒衣", "外套", "卫衣")):
        return "外搭短袖或背心都可以，换季和早晚出门时比较好搭。"
    return "版型和细节适合日常穿搭，搭配现有裤装或鞋子都比较直接。"


def _match_line(category: str) -> str:
    if any(word in category for word in ("连衣裙", "裙")):
        return "搭配凉鞋、小白鞋都可以，偏日常也适合周末出门。"
    if any(word in category for word in ("防晒衣", "外套", "卫衣")):
        return "搭配短袖、长裤或短裤都可以，页面图片可重点看颜色和版型。"
    return "搭配运动鞋、凉鞋都可以，偏日常也适合上学和周末出门。"


def _fallback_content(product: dict[str, Any]) -> str:
    category = _category(product)
    material = _material(product)
    season = _season(product)
    audience = _audience(product)
    scene = _scene(product)
    color = _first_token(_text(product.get("color")))
    sizes = _text(product.get("sizes"))
    lines = [
        f"这款{category}适合{audience}{scene}，{season}日常穿比较省心。",
        f"面料信息是{material}，页面重点可以看材质、版型和做工细节。",
        _structure_line(category),
        _match_line(category),
    ]
    if sizes:
        lines.append(f"尺码段：{sizes}，下单前建议按身高体重对照尺码表。")
    if color:
        lines.append(f"颜色可先看{color}，实际颜色和尺码以详情页可选项为准。")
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
        f"#{_audience(product)}穿搭",
        "#幼儿园穿搭",
        "#淘宝童装",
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
        tag = re.sub(r"\s+", "", tag)[:14]
        if tag not in cleaned:
            cleaned.append(tag)
    return cleaned[:6]


def _score(title: str, content: str, tags: list[str]) -> tuple[int, list[str]]:
    score = 100
    reasons: list[str] = []
    if not 16 <= len(title) <= 30:
        score -= 12
        reasons.append("标题长度需要适合淘宝内容卡片展示")
    if not 120 <= len(content) <= 260:
        score -= 10
        reasons.append("正文需要保持商品说明完整但不要过长")
    if len(tags) < 4:
        score -= 8
        reasons.append("标签需要覆盖淘宝搜索词")
    if any(word in title + content for word in ABSOLUTE_WORDS + UNVERIFIED_PROMOTION_WORDS):
        score -= 18
        reasons.append("存在夸张或未证实描述")
    if "\n" not in content:
        score -= 6
        reasons.append("正文需要分行便于移动端阅读")
    return max(0, score), reasons or ["通过千牛图文基础检查"]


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
            _audience(product),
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


def generate_qianniu_copy_sync(product: dict[str, Any]) -> dict[str, Any]:
    return _normalize_note(
        product,
        {
            "title": _fallback_title(product),
            "content": _fallback_content(product),
            "tags": _tags(product),
        },
    )


async def generate_qianniu_copy(product: dict[str, Any]) -> dict[str, Any]:
    user_prompt = f"""请为这个童装商品生成千牛/淘宝图文文案。

商品信息：
{json.dumps(product, ensure_ascii=False, indent=2)}

要求：
- 标题必须出现明确品类词，适合淘宝内容卡片和搜索识别。
- 正文不要超过260字，不写小红书语气，不写置顶评论。
- 必须使用商品真实字段，不编造克重、销量、返单、工厂、检测报告、认证、功效。
- 如果材质字段是“其他材质(100%)”，这里的 100% 不代表 100% 棉；即使面料字段是“棉”，也只能写“棉类面料”，禁止写“纯棉/100%棉”。
- 如果材质是 100% 棉，只能写“100%棉/纯棉”，不要扩写成“亲肤、不闷热、不缩水”等未证实卖点。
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
            "[QianniuCopywriter] model=%s %s+%s tokens cost=%s",
            usage.model,
            usage.input_tokens,
            usage.output_tokens,
            usage.cost_rmb,
        )
        if result.get("_error"):
            logger.warning("[QianniuCopywriter] LLM unavailable: %s", result.get("_error"))
            return generate_qianniu_copy_sync(product)
        return _normalize_note(product, result)
    except Exception:
        logger.exception("[QianniuCopywriter] fallback to deterministic copy")
        return generate_qianniu_copy_sync(product)
