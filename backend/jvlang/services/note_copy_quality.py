"""Quality gate for XHS note copy.

This module keeps the LLM flexible while making the final copy predictable:
facts must come from product data or vision text, risky claims are softened,
and title/body/tags are normalized before they reach the publisher.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from jvlang.utils.material_claims import (
    confirms_cotton_material,
    is_generic_material,
    safe_material_tag_label,
    sanitize_cotton_claims,
)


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
    "洗多了不会裂开": "细节更有质感",
    "不会裂开": "细节更有质感",
    "不开胶": "日常穿更省心",
    "耐洗": "日常打理省心些",
    "随便洗": "按水洗标打理就好",
    "怎么洗都": "按水洗标打理更稳",
    "真不闷": "日常穿更舒服",
    "不闷": "日常穿更舒服",
    "不勒肚子": "活动起来更自在",
    "勒肚子": "活动起来更自在",
    "透气": "日常穿更舒服",
    "吸汗": "日常穿更舒服",
    "排汗": "日常穿更舒服",
    "速干": "日常打理省心些",
    "凉快": "夏天穿更清爽",
    "冰凉": "夏天穿更清爽",
    "零甲醛": "",
    "抗菌": "",
}

ADULT_STYLE_REPLACEMENTS = {
    "显瘦": "利落",
    "不显黑": "不挑人",
    "显白": "衬得干净",
    "黄皮娃": "孩子",
    "黄皮": "日常",
    "不挑身材": "活动自在",
    "辣妹": "活泼",
    "小香风": "精致感",
    "高级感": "干净感",
    "氛围感": "拍照感",
    "炸街": "出门",
    "娃穿上就不想脱": "孩子穿着舒服",
    "不想脱": "穿着舒服",
    "女宝": "女童",
    "男宝": "男童",
    "宝宝": "儿童",
    "娃": "孩子",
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

SCENE_TAGS = ["幼儿园穿搭", "儿童ootd", "周末出游", "童装上新", "日常穿搭"]

TITLE_HYPE_WORDS = [
    "被追着问", "被问了好几次", "被问爆", "问爆", "被夸爆", "回头率",
    "人见人夸", "谁穿谁好看",
]

TITLE_DETAIL_WORDS = [
    "条纹", "格子", "碎花", "印花", "小马", "刺绣", "蝴蝶结", "荷叶边",
    "圆领", "翻领", "短袖", "长袖", "背带", "连帽", "拼色", "蕾丝",
]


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


def _normalize_gender(value: str) -> str:
    gender = _text(value)
    if gender in {"女", "女孩", "女宝", "女宝宝"}:
        return "女童"
    if gender in {"男", "男孩", "男宝", "男宝宝"}:
        return "男童"
    return gender


def _material_confirms_cotton(material: str) -> bool:
    return confirms_cotton_material(material)


def _material_copy_phrase(material: str, fabric: str = "") -> str:
    material = _text(material)
    fabric = _text(fabric)
    if not material and not fabric:
        return ""
    if confirms_cotton_material(material):
        return "棉质面料"
    label = safe_material_tag_label(material, fabric)
    if label == "棉类面料":
        return "棉类面料"
    if "棉" in label:
        return "棉感面料"
    source = material if material and not is_generic_material(material) else fabric
    if "聚酯" in source or "涤纶" in source:
        return "日常好打理的面料"
    if len(source) > 8 or re.search(r"[%()（）\d]", source):
        return ""
    return source


def _material_tag(material: str, fabric: str = "") -> str:
    phrase = _material_copy_phrase(material, fabric)
    if phrase == "棉质面料":
        return "棉质童装"
    if phrase == "棉类面料":
        return "棉类童装"
    if phrase == "棉感面料":
        return "棉感童装"
    if phrase == "日常好打理的面料":
        return ""
    return phrase


def _infer_product_type(product: dict[str, Any]) -> str:
    haystack = "".join(_text(product.get(k)) for k in ("name", "category", "style"))
    return _contains_any(haystack, TYPE_WORDS) or "童装"


def _extract_keywords(text: str, candidates: list[str]) -> list[str]:
    return [word for word in candidates if word and word in text]


def _product_fact_text(product: dict[str, Any]) -> str:
    keys = (
        "name", "title", "category", "style", "season", "material", "fabric",
        "color", "sizes", "gender", "safety_level",
    )
    return "".join(_text(product.get(k)) for k in keys)


def _title_has_unsupported_detail(title: str, product: dict[str, Any]) -> str:
    product_text = _product_fact_text(product)
    for word in TITLE_DETAIL_WORDS:
        if word in title and word not in product_text:
            return word
    return ""


def _title_is_too_hyped(title: str) -> str:
    return _contains_any(title, TITLE_HYPE_WORDS)


def _compact_title_pattern(product: dict[str, Any], facts: list[str]) -> str:
    product_text = _product_fact_text(product)
    product_patterns = _extract_keywords(product_text, PATTERN_WORDS)
    if "条纹" in product_patterns and "小马" in product_patterns:
        return "条纹小马"
    if "条纹" in product_patterns and "刺绣" in product_patterns:
        return "条纹刺绣"
    if "小马" in product_patterns:
        return "小马"
    if product_patterns:
        return "".join(product_patterns[:2])
    return _contains_any("".join(facts), PATTERN_WORDS)


def extract_note_facts(product: dict[str, Any], vision_brief: str = "") -> list[str]:
    facts: list[str] = []

    for key in ("style", "season", "material", "fabric", "color", "sizes", "gender", "safety_level"):
        value = _text(product.get(key))
        if value:
            if key == "material" and is_generic_material(value):
                continue
            facts.append(_normalize_gender(value) if key == "gender" else value)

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

    for phrase, replacement in ADULT_STYLE_REPLACEMENTS.items():
        if phrase in result:
            result = result.replace(phrase, replacement)
            reasons.append(f"替换成人女装话术: {phrase}")

    material = _text(product.get("material"))
    fabric = _text(product.get("fabric"))
    safety = _text(product.get("safety_level"))
    result, material_reasons = sanitize_cotton_claims(
        result,
        material=material,
        fabric=fabric,
        confirmed_percent_replacement="棉质面料",
    )
    reasons.extend(material_reasons)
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
    pattern = _compact_title_pattern(product, facts)
    season = _text(product.get("season"))
    color = _text(product.get("color")).split("、")[0].split(",")[0]
    gender = _normalize_gender(_text(product.get("gender")))
    scene = _contains_any("".join(facts), SCENE_WORDS) or "幼儿园"

    candidates = []
    if (
        raw_title
        and not any(word in raw_title for word in ADULT_STYLE_REPLACEMENTS)
        and not _title_is_too_hyped(raw_title)
        and not _title_has_unsupported_detail(raw_title, product)
    ):
        candidates.append(_shorten_title(raw_title))
    if pattern and product_type:
        candidates.append(f"{pattern}{product_type}{scene}日常穿")
        candidates.append(f"{pattern}{product_type}上学周末都能穿")
        candidates.append(f"{pattern}{product_type}日常拍照很清爽")
    if season and product_type:
        candidates.append(f"{gender}{season}{product_type}这样穿省心" if gender else f"{season}{product_type}这样穿省心")
    if color and product_type:
        candidates.append(f"{color}{product_type}日常很干净")
    candidates.append(f"{product_type}上学周末都好搭")

    clean: list[str] = []
    seen = set()
    for item in candidates:
        item = _shorten_title(item)
        if not item or item in seen:
            continue
        seen.add(item)
        clean.append(item)
    return clean[:5]


def _pick_title(candidates: list[str], facts: list[str]) -> str:
    def score(title: str) -> int:
        points = 0
        if 8 <= len(title) <= MAX_TITLE_LEN:
            points += 5
        if any(f and f in title for f in facts):
            points += 4
        if not any(w in title for w in ABSOLUTE_REPLACEMENTS):
            points += 3
        if not any(w in title for w in ADULT_STYLE_REPLACEMENTS):
            points += 3
        if any(w in title for w in TYPE_WORDS):
            points += 2
        if any(w in title for w in SCENE_WORDS):
            points += 2
        return points

    return max(candidates or ["童装这套日常好搭"], key=score)


def _compose_body(product: dict[str, Any], facts: list[str], raw_content: str) -> str:
    product_type = _infer_product_type(product)
    name = _text(product.get("name") or product.get("title"))
    pattern = _contains_any("".join(facts) + name, PATTERN_WORDS)
    color = _text(product.get("color")).split("、")[0].split(",")[0]
    material = _text(product.get("material"))
    fabric = _text(product.get("fabric"))
    season = _text(product.get("season"))
    scene = _contains_any("".join(facts), SCENE_WORDS) or "幼儿园"
    if scene == "日常":
        scene = "幼儿园"
    motif = _contains_any("".join(facts) + name, ["小马", "蝴蝶结", "荷叶边", "刺绣", "印花", "拼色", "蕾丝"])

    selected: list[str] = []
    for sentence in _split_sentences(raw_content):
        if len("".join(selected)) > 130:
            break
        if len(sentence) < 4:
            continue
        if any(bad in sentence for bad in list(ABSOLUTE_REPLACEMENTS) + TEMPLATE_PHRASES + list(ADULT_STYLE_REPLACEMENTS)):
            continue
        if any(claim in sentence for claim in UNVERIFIED_CLAIMS):
            continue
        selected.append(sentence)

    lead_bits = [pattern, product_type]
    lead = "".join([b for b in lead_bits if b]) or product_type
    body_lines = [f"这套{lead}更适合{scene}和日常穿，不是特别夸张的款，但孩子穿起来很清爽。"]

    detail = []
    if color:
        detail.append(f"{color}是比较柔和的色调")
    material_phrase = _material_copy_phrase(material, fabric)
    if material_phrase:
        detail.append(f"{material_phrase}更适合日常穿")
    if detail:
        body_lines.append("，".join(detail) + "，配小白鞋或者凉鞋都顺。")

    if motif and pattern and motif != pattern:
        body_lines.append(f"{motif}和{pattern}放在一起有记忆点，比普通基础款更活泼一点。")
    elif pattern:
        body_lines.append(f"{pattern}细节有记忆点，比普通基础款更活泼一点。")
    elif selected:
        body_lines.append(selected[0] + "。")

    scene_bits = []
    if season:
        scene_bits.append(season)
    scene_bits.extend(["上学", "周末出门", "拍照"])
    body_lines.append(f"{'、'.join(scene_bits)}都能穿，左下角链接看颜色，尺码拿不准可以评论区问我。")

    selected = body_lines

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
    for phrase, replacement in ADULT_STYLE_REPLACEMENTS.items():
        tag = tag.replace(phrase, replacement)
    tag = tag.lstrip("#＃")
    tag = re.sub(r"[^\w\u4e00-\u9fff]", "", tag)
    tag = tag.replace("_", "")
    return tag[:8]


def _tag_allowed(tag: str, product: dict[str, Any]) -> bool:
    material = _text(product.get("material"))
    safety = _text(product.get("safety_level"))
    if tag == "纯棉" and not _material_confirms_cotton(material):
        return False
    if "纯棉" in tag or "100" in tag or "宝宝" in tag:
        return False
    if tag == "A类" and "A" not in safety.upper() and "a" not in safety:
        return False
    blocked = list(ABSOLUTE_REPLACEMENTS) + list(UNVERIFIED_CLAIMS) + list(ADULT_STYLE_REPLACEMENTS)
    return not any(bad in tag for bad in blocked)


def _build_tags(product: dict[str, Any], facts: list[str], raw_tags: Any) -> list[str]:
    product_type = _infer_product_type(product)
    gender = _normalize_gender(_text(product.get("gender")))
    season = _text(product.get("season"))
    style = _text(product.get("style"))
    pattern = _contains_any("".join(facts), PATTERN_WORDS)
    material = _text(product.get("material"))
    fabric = _text(product.get("fabric"))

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
        _material_tag(material, fabric),
        *SCENE_TAGS,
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
        score -= min(10, 3 * len(risk_reasons))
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

    safe_content, risk_reasons = _apply_risk_filters(raw_content, product)
    safe_title, title_risks = _apply_risk_filters(raw_title, product)
    safe_pinned, pinned_risks = _apply_risk_filters(raw_pinned, product)
    risk_reasons.extend(title_risks)
    risk_reasons.extend(pinned_risks)

    risky_title_words = (
        list(ADULT_STYLE_REPLACEMENTS)
        + list(UNVERIFIED_CLAIMS)
        + list(ABSOLUTE_REPLACEMENTS)
    )
    title_for_candidates = "" if any(word in raw_title for word in risky_title_words) else safe_title
    title_candidate_check = title_for_candidates
    unsupported_title_detail = _title_has_unsupported_detail(title_candidate_check, product)
    hyped_title = _title_is_too_hyped(title_candidate_check)
    if unsupported_title_detail:
        risk_reasons.append(f"标题装饰词未在商品字段确认: {unsupported_title_detail}")
        title_for_candidates = ""
    if hyped_title:
        risk_reasons.append(f"标题表达过度夸张: {hyped_title}")
        title_for_candidates = ""
    title_candidates = _build_title_candidates(product, facts, title_for_candidates)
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
