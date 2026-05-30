NEGATIVE_KW = ["尺码", "偏小", "偏大", "色差", "掉色", "起球", "异味", "薄", "粗糙"]


def calc_effective_return_rate(base_return_rate: float, age_range: str, category_baseline: float, raw_text: str = "") -> float:
    age_multiplier = {"0-3": 1.2, "4-8": 1.0, "9-14": 0.9}.get(age_range, 1.0)
    hits = sum(1 for kw in NEGATIVE_KW if kw in (raw_text or ""))
    keyword_penalty = hits * 0.02
    blended = base_return_rate * 0.5 + category_baseline * 0.3 + (base_return_rate * age_multiplier) * 0.2
    return min(0.5, blended + keyword_penalty)


def calc_return_risk_score(effective_return_rate: float) -> float:
    return max(0, 100 - effective_return_rate * 200)
