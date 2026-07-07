"""20 个高质量候选保障机制"""
import json


def apply_quality_gate(scored_candidates: list[dict], min_score: int = 60, max_count: int = 20) -> list[dict]:
    """质量闸门：过滤 score < min_score 的候选，最多返回 max_count 个"""
    qualified = [s for s in scored_candidates if s.get("total_score", 0) >= min_score]
    qualified.sort(key=lambda x: x.get("total_score", 0), reverse=True)
    return qualified[:max_count]


def validate_data_completeness(candidate: dict) -> tuple[bool, list[str]]:
    """检查候选数据完整度。返回 (是否>=90%, 缺失字段列表)"""
    required = ["title", "main_image_url", "cost_price", "source_item_id"]
    optional = ["season", "age_range", "gender", "material", "shop_name", "safety_class"]
    missing = [f for f in required if not candidate.get(f)]
    missing += [f for f in optional if not candidate.get(f)]
    total = len(required) + len(optional)
    present = total - len(missing)
    return present / total >= 0.9, missing
