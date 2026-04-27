"""风险评分规则、安全模式应用及通用文本工具。"""
from __future__ import annotations

from typing import Any


def _list_text(value: Any) -> str:
    if isinstance(value, list):
        return "、".join(str(v).strip() for v in value if str(v).strip())
    return str(value or "").strip()


def _normalize_marketing_text(text: str) -> str:
    if not text:
        return ""
    swaps = {
        "爆款": "热门",
        "必买": "推荐",
        "怒推": "推荐",
        "顶级": "优选",
        "医用级": "安全材质",
        "母婴级": "亲肤材质",
        "权威认证": "可信信息",
    }
    for old, new in swaps.items():
        text = text.replace(old, new)
    return text.strip()


def _compressed_points(info: dict[str, Any], limit: int = 2) -> list[str]:
    raw = info.get("key_features") or []
    if not isinstance(raw, list):
        raw = [raw]
    points: list[str] = []
    for item in raw:
        text = _normalize_marketing_text(str(item or "").strip())
        if not text:
            continue
        text = text[:18]
        points.append(text)
        if len(points) >= limit:
            break
    return points


def score_floor_generation_risk(task_type: str, floor_name: str, prompt_cn: str, info: dict[str, Any], preserve: str = "outfit") -> dict[str, Any]:
    score = 0
    reasons: list[str] = []
    text = f"{floor_name} {prompt_cn} {info.get('user_extra', '')} {info.get('hero_selling_points', '')}"
    if task_type == "hero" and info.get("reference_analysis"):
        score += 15
        reasons.append("参考模板主图")
    if "儿童" in text or "童装" in text or info.get("age_range"):
        score += 10
        reasons.append("儿童商品")
    marketing_tokens = ["卖点", "标签", "文案", "海报", "A类", "母婴", "认证", "保障", "热推", "上新"]
    hits = sum(1 for token in marketing_tokens if token in text)
    if hits:
        score += min(30, hits * 5)
        reasons.append("营销文案密度高")
    if preserve == "loose":
        score += 10
        reasons.append("创意自由度高")
    if "主图 3" in floor_name or "核心卖点" in floor_name:
        score += 20
        reasons.append("卖点主图高风险")
    if "主图 1" in floor_name or "首图" in floor_name:
        score += 10
        reasons.append("首图含文案")
    if len(text) > 220:
        score += 15
        reasons.append("提示词过长")

    score = min(score, 100)
    if score >= 80:
        mode = "ultra_safe"
    elif score >= 60:
        mode = "textless_safe"
    elif score >= 35:
        mode = "compressed"
    else:
        mode = "normal"
    return {"risk_score": score, "risk_reasons": reasons, "prompt_mode": mode}


def _apply_prompt_mode(prompt_cn: str, info: dict[str, Any], floor_name: str, prompt_mode: str) -> str:
    safe_points = _compressed_points(info, limit=1)
    safe_point = safe_points[0] if safe_points else "舒适亲肤"
    if prompt_mode == "normal":
        return prompt_cn
    if prompt_mode == "compressed":
        return f"{prompt_cn}。降敏要求:保留原商品与结构,减少营销措辞与贴纸感,最多保留一个短卖点『{safe_point}』,不要长句堆叠"
    if prompt_mode == "textless_safe":
        return f"{prompt_cn}。降敏要求:保留原商品与结构,不要渲染可读长中文,不做多标签贴片,以无字或极少字方式表达『{safe_point}』"
    return f"{prompt_cn}。超安全模式:优先生成稳定商品图,不渲染可读文字,不使用营销贴纸,不做海报化堆叠,只保留当前商品主体与参考图结构"
