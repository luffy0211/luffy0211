"""Quality gate for XHS note copy.

This module keeps the LLM flexible while making the final copy predictable:
facts must come from product data or vision text, risky claims are softened,
and title/body/tags are normalized before they reach the publisher.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


MAX_TITLE_LEN = 20
MIN_BODY_LEN = 80
MAX_BODY_LEN = 220

ABSOLUTE_REPLACEMENTS = {
    "闭眼入": "可以看看",
    "无脑入": "可以看看",
    "必买": "可以看看",
    "全网最低": "",
    "最便宜": "",
    "最好": "比较合适",
    "天花板": "",
    "封神": "",
    "神器": "",
    "绝绝子": "",
    "YYDS": "",
    "100%安全": "",
    "永久": "",
}

TEMPLATE_PHRASES = [
    "首先",
    "其次",
    "最后",
    "总的来说",
    "综上所述",
    "值得注意的是",
    "不难发现",
    "让我们一起",
]

UNVERIFIED_CLAIMS = {
    "不起球": "日常打理省心些",
    "不掉色": "建议深浅色分开洗",
    "不缩水": "洗后自然晾干更稳",
    "不变形": "领口做得比较利落",
    "零甲醛": "",
    "抗菌": "",
}

PATTERN_WORDS = [
    "条纹", "格子", "碎花", "印花", "小马", "刺绣", "蝴蝶结", "荷叶边",
    "圆领", "翻领", "短袖", "长袖", "背带", "连帽", "拼色", "蕾丝",
]

TYPE_WORDS = [
    "套装", "连衣裙", "T恤", "短裤", "长裤", "卫衣", "外套", "衬衫",
    "半身裙", "打底衫", "运动服", "牛仔裤", "童装",
]

SCENE_WORDS = ["幼儿园", "上学", "周末", "出游", "日常", "居家", "运动", "体育课"]


@dataclass
class CopyQuality:
    title: str
    content: str
    tags: list[str]
    pinned_comment: str
    title_candidates: list[str]
    facts_used: list[str]
    quality_score: int
    quality_reasons: list[str]

    def as_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "content": self.content,
            "tags": self.tags,
            "pinned_comment": self.pinned_comment,
            "title_candidates": self.title_candidates,
            "facts_used": self.facts_used,
            "quality_score": self.quality_score,
            "quality_reasons": self.quality_reasons,
        }


def _text(value: Any) -> str:
    return str(value or "").strip()


def _collapse_spaces(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _clean_line(value: str) -> str:
    value = _text(value)
    value = re.sub(r"[😀-🙏🌀-🗿🚀-🛿☀-⛿✀-➿]+", "", value)
    value = value.replace("！", "").replace("!", "")
    value = re.sub(r"[。；;，,]+$", "", value)
    return _collapse_spaces(value)


def _shorten_title(title: str) -> str:
    title = _clean_line(title)
    title = re.sub(r"[#【】\[\]「」]", "", title)
    if len(title) <= MAX_TITLE_LEN:
        return title
    cut = title[:MAX_TITLE_LEN]
    return re.sub(r"[，、：:。]+$", "", cut)


def _split_sentences(text: str) -> list[str]:
    text = re.sub(r"\n+", "。", _text(text))
    parts = re.split(r"(?<=[。！？?])|[；;]", text)
    return [_clean_line(p) for p in parts if _clean_line(p)]


def _contains_any(text: str, words: list[str]) -> str:
    for word in words:
        if word and word in text:
            return word
    return ""


def _infer_product_type(product: dict[str, Any]) -> str:
    haystack = "".join(_text(product.get(k)) for k in ("name", "category", "style"))
    return _contains_any(haystack, TYPE_WORDS) or "童装"


def _extract_keywords(text: str, candidates: list[str]) -> list[str]:
    return [word for word in candidates if word and word in text]


def extract_note_facts(product: dict[str, Any], vision_brief: str = "") -> list[str]:
    facts: list[str] = []

    for key in ("style", "season", "material", "fabric", "color", "sizes", "gender", "safety_level"):
        value = _text(product.get(key))
        if value:
            facts.append(value)

    name = _text(product.get("name") or product.get("title"))
    facts.extend(_extract_keywords(name, TYPE_WORDS + PATTERN_WORDS))
    facts.extend(_extract_keywords(vision_brief, PATTERN_WORDS + SCENE_WORDS))

    clean: list[str] = []
    seen = set()
    for fact in facts:
        fact = _clean_line(fact).strip("#")
        if not fact or fact in seen:
            continue
        seen.add(fact)
        clean.append(fact)
    return clean[:12]


def _apply_risk_filters(text: str, product: dict[str, Any]) -> tuple[str, list[str]]:
    reasons: list[str] = []
    result = _text(text)

    for bad, replacement in ABSOLUTE_REPLACEMENTS.items():
        if bad in result:
            result = result.replace(bad, replacement)
            reasons.append(f"替换绝对化表达: {bad}")

    for phrase in TEMPLATE_PHRASES:
        if phrase in result:
            result = result.replace(phrase, "")
            reasons.append(f"删除模板话术: {phrase}")

    for claim, replacement in UNVERIFIED_CLAIMS.items():
        if claim in result:
            result = result.replace(claim, replacement)
            reasons.append(f"软化未证实承诺: {claim}")

    material = _text(product.get("material") or product.get("fabric"))
    safety = _text(product.get("safety_level"))
    if "纯棉" in result and "纯棉" not in material and "100%棉" not in material and "100% 棉" not in material:
        result = result.replace("纯棉", "棉感")
        reasons.append("纯棉未在商品字段确认")
    if "A类" in result and "A" not in safety.upper() and "a" not in safety:
        result = result.replace("A类", "")
        reasons.append("A类未在安全等级确认")

    result = re.sub(r"第[一二三四五六七八九十\d]+[套版次].{0,12}", "", result)
    result = re.sub(r"好几家厂|找了几家厂|改了[一二三四五六七八九十\d]+次|打版.{0,12}", "", result)
    result = re.sub(r"\n{3,}", "\n\n", result)
    result = re.sub(r"[ 　]{2,}", " ", result)
    return result.strip(), reasons


def _build_title_candidates(product: dict[str, Any], facts: list[str], raw_title: str) -> list[str]:
    product_type = _infer_product_type(product)
    name = _text(product.get("name") or product.get("title"))
    pattern = _contains_any("".join(facts) + name, PATTERN_WORDS)
    season = _text(product.get("season"))
    color = _text(product.get("color")).split("、")[0].split(",")[0]

    candidates = []
    if raw_title:
        candidates.append(_shorten_title(raw_title))
    if pattern and product_type:
        candidates.append(f"{pattern}{product_type}日常很出片")
    if season and product_type:
        candidates.append(f"{season}{product_type}这样穿省心")
    if color and product_type:
        candidates.append(f"{color}{product_type}很显干净")
    candidates.append(f"{product_type}这套日常好搭")

    clean: list[str] = []
    seen = set()
    for item in candidates:
        item = _shorten_title(item)
        if not item or item in seen:
            continue
        seen.add(item)
        clean.append(item)
    return clean[:4]


def _pick_title(candidates: list[str], facts: list[str]) -> str:
    def score(title: str) -> int:
        points = 0
        if 8 <= len(title) <= MAX_TITLE_LEN:
            points += 5
        if any(f and f in title for f in facts):
            points += 4
        if not any(w in title for w in ABSOLUTE_REPLACEMENTS):
            points += 3
        if any(w in title for w in TYPE_WORDS):
            points += 2
        return points

    return max(candidates or ["童装这套日常好搭"], key=score)


def _compose_body(product: dict[str, Any], facts: list[str], raw_content: str) -> str:
    product_type = _infer_product_type(product)
    name = _text(product.get("name") or product.get("title"))
    pattern = _contains_any("".join(facts) + name, PATTERN_WORDS)
    color = _text(product.get("color")).split("、")[0].split(",")[0]
    material = _text(product.get("material") or product.get("fabric"))
    season = _text(product.get("season"))
    scene = _contains_any("".join(facts), SCENE_WORDS) or "日常"

    selected: list[str] = []
    for sentence in _split_sentences(raw_content):
        if len("".join(selected)) > 130:
            break
        if len(sentence) < 4:
            continue
        if any(bad in sentence for bad in list(ABSOLUTE_REPLACEMENTS) + TEMPLATE_PHRASES):
            continue
        selected.append(sentence)

    if len("".join(selected)) < 60:
        lead_bits = [pattern, product_type]
        lead = "".join([b for b in lead_bits if b]) or product_type
        selected = [f"这套{lead}我会放在日常款里，第一眼不是很夸张，但上身很干净。"]
        detail = []
        if color:
            detail.append(f"颜色是{color}")
        if material:
            detail.append(f"材质写的是{material}")
        if pattern:
            detail.append(f"{pattern}细节比基础款更有记忆点")
        if detail:
            selected.append("，".join(detail) + "。")
        selected.append(f"{scene}、周末出门都能穿，配小白鞋或者凉鞋都顺。")
    else:
        selected = selected[:4]

    closing = "左下角链接看颜色，尺码拿不准评论区问我。"
    if not any("左下角" in s or "链接" in s for s in selected):
        selected.append(closing)

    body = "\n\n".join(selected)
    if len(body) > MAX_BODY_LEN:
        sentences = _split_sentences(body)
        trimmed: list[str] = []
        for sentence in sentences:
            if len("\n\n".join(trimmed + [sentence, closing])) > MAX_BODY_LEN:
                break
            trimmed.append(sentence)
        if not any("左下角" in s or "链接" in s for s in trimmed):
            trimmed.append(closing)
        body = "\n\n".join(trimmed)

    if len(body) < MIN_BODY_LEN:
        extra = f"这类{product_type}最重要是好搭，不用每天早上想太多。"
        body = body + "\n\n" + extra
    return body.strip()


def _clean_tag(tag: Any) -> str:
    tag = _clean_line(str(tag or ""))
    tag = tag.lstrip("#＃")
    tag = re.sub(r"[^\w\u4e00-\u9fff]", "", tag)
    tag = tag.replace("_", "")
    return tag[:8]


def _tag_allowed(tag: str, product: dict[str, Any]) -> bool:
    material = _text(product.get("material") or product.get("fabric"))
    safety = _text(product.get("safety_level"))
    if tag == "纯棉" and "纯棉" not in material and "100%棉" not in material and "100% 棉" not in material:
        return False
    if tag == "A类" and "A" not in safety.upper() and "a" not in safety:
        return False
    return not any(bad in tag for bad in ABSOLUTE_REPLACEMENTS)


def _build_tags(product: dict[str, Any], facts: list[str], raw_tags: Any) -> list[str]:
    product_type = _infer_product_type(product)
    gender = _text(product.get("gender"))
    season = _text(product.get("season"))
    style = _text(product.get("style"))
    pattern = _contains_any("".join(facts), PATTERN_WORDS)
    material = _text(product.get("material") or product.get("fabric"))

    tags: list[str] = []
    if isinstance(raw_tags, str):
        raw_tags = re.split(r"[\s,，#]+", raw_tags)
    if isinstance(raw_tags, list):
        tags.extend(_clean_tag(t) for t in raw_tags)

    tags.extend([
        f"{gender}{product_type}" if gender and product_type != "童装" else product_type,
        f"{season}童装" if season else "",
        style,
        pattern,
        _clean_tag(material) if material and len(material) <= 8 else "",
        "幼儿园穿搭",
        "日常穿搭",
        "童装上新",
    ])

    clean: list[str] = []
    seen = set()
    for tag in tags:
        tag = _clean_tag(tag)
        if len(tag) < 2 or tag in seen or not _tag_allowed(tag, product):
            continue
        seen.add(tag)
        clean.append(tag)
    return clean[:7]


def _clean_pinned(product: dict[str, Any], pinned: str) -> str:
    pinned = _clean_line(pinned)
    if not pinned or len(pinned) > 60:
        sizes = _text(product.get("sizes"))
        color = _text(product.get("color")).split("、")[0].split(",")[0]
        if sizes:
            pinned = f"尺码段是{sizes}，左下角看颜色，拿不准评论区问我。"
        elif color:
            pinned = f"{color}这色日常好搭，左下角链接看详情，拿不准评论区问我。"
        else:
            pinned = "左下角链接看详情，尺码和颜色拿不准评论区问我。"
    return pinned[:60]


def _score_copy(title: str, content: str, tags: list[str], facts_used: list[str], risk_reasons: list[str]) -> tuple[int, list[str]]:
    score = 100
    reasons: list[str] = []
    if not 8 <= len(title) <= MAX_TITLE_LEN:
        score -= 12
        reasons.append("标题长度不稳")
    if len(content) < MIN_BODY_LEN or len(content) > MAX_BODY_LEN:
        score -= 10
        reasons.append("正文长度不在建议区间")
    if len(facts_used) < 2:
        score -= 18
        reasons.append("真实商品事实覆盖不足")
    if len(tags) < 5:
        score -= 8
        reasons.append("标签数量不足")
    if not any(mark in content for mark in ("？", "?")) and "问我" not in content:
        score -= 5
        reasons.append("缺少互动提问")
    if risk_reasons:
        score -= min(20, 5 * len(risk_reasons))
        reasons.extend(risk_reasons[:3])
    return max(0, min(100, score)), reasons or ["通过基础质检"]


def optimize_note_copy(
    product: dict[str, Any],
    raw_note: dict[str, Any],
    vision_brief: str = "",
) -> dict[str, Any]:
    facts = extract_note_facts(product, vision_brief)

    raw_title = _text(raw_note.get("title"))
    raw_content = _text(raw_note.get("content"))
    raw_pinned = _text(raw_note.get("pinned_comment"))

    combined, risk_reasons = _apply_risk_filters(
        "\n@@TITLE@@\n".join([raw_content, raw_title, raw_pinned]),
        product,
    )
    parts = combined.split("\n@@TITLE@@\n")
    safe_content = parts[0] if parts else raw_content
    safe_title = parts[1] if len(parts) > 1 else raw_title
    safe_pinned = parts[2] if len(parts) > 2 else raw_pinned

    title_candidates = _build_title_candidates(product, facts, safe_title)
    title = _pick_title(title_candidates, facts)
    content = _compose_body(product, facts, safe_content)
    content, more_risks = _apply_risk_filters(content, product)
    risk_reasons.extend(more_risks)
    tags = _build_tags(product, facts, raw_note.get("tags", []))
    pinned = _clean_pinned(product, safe_pinned)

    full_text = f"{title}\n{content}\n{' '.join(tags)}"
    facts_used = [fact for fact in facts if fact and fact in full_text][:6]
    if len(facts_used) < 2:
        for fact in facts:
            if fact not in facts_used:
                facts_used.append(fact)
            if len(facts_used) >= 2:
                break

    score, reasons = _score_copy(title, content, tags, facts_used, risk_reasons)
    return CopyQuality(
        title=title,
        content=content,
        tags=tags,
        pinned_comment=pinned,
        title_candidates=title_candidates,
        facts_used=facts_used,
        quality_score=score,
        quality_reasons=reasons,
    ).as_dict()
