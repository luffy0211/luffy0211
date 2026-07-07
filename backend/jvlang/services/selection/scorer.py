"""8 维规则评分 + LLM pipeline 编排"""
import json
import logging
from datetime import datetime
from sqlalchemy import select
from jvlang.database import async_session
from jvlang.models import SelectionTask, SelectionCandidate, SelectionScore, ChildwearTaxonomy

logger = logging.getLogger(__name__)

STRATEGY_WEIGHTS = {
    "trend":       {"trend_momentum": 0.30, "blue_ocean": 0.05, "season_fit": 0.12, "profit_potential": 0.13, "compliance_safety": 0.10, "audience_match": 0.10, "return_risk": 0.12, "supply_stability": 0.08},
    "blue_ocean":  {"trend_momentum": 0.08, "blue_ocean": 0.30, "season_fit": 0.10, "profit_potential": 0.18, "compliance_safety": 0.10, "audience_match": 0.08, "return_risk": 0.08, "supply_stability": 0.08},
    "profit":      {"trend_momentum": 0.05, "blue_ocean": 0.08, "season_fit": 0.08, "profit_potential": 0.38, "compliance_safety": 0.10, "audience_match": 0.10, "return_risk": 0.13, "supply_stability": 0.08},
    "season":      {"trend_momentum": 0.08, "blue_ocean": 0.08, "season_fit": 0.30, "profit_potential": 0.14, "compliance_safety": 0.10, "audience_match": 0.12, "return_risk": 0.10, "supply_stability": 0.08},
    "new_arrival": {"trend_momentum": 0.12, "blue_ocean": 0.18, "season_fit": 0.10, "profit_potential": 0.12, "compliance_safety": 0.13, "audience_match": 0.10, "return_risk": 0.10, "supply_stability": 0.15},
}

HARD_FILTERS = {
    "trend":       lambda d: d.get("trend_momentum", 0) >= 60,
    "blue_ocean":  lambda d: d.get("blue_ocean", 0) >= 70,
    "profit":      lambda d: d.get("profit_margin", 0) >= 0.20,
    "season":      lambda d: d.get("season_fit", 0) >= 50,
    "new_arrival": lambda d: d.get("supply_stability", 0) >= 60,
}


async def score_pipeline(task_id: int, crawl_results: list[dict]) -> int:
    """完整评分流水线：规则评分 -> LLM 分析 -> top 20。返回入库数量。"""
    from jvlang.services.selection.normalizer import ingest_candidates
    candidate_ids = await ingest_candidates(task_id, crawl_results)

    if len(candidate_ids) < 10:
        async with async_session() as session:
            task = await session.get(SelectionTask, task_id)
            if task:
                task.status = "failed"
                task.error_msg = f"清洗后候选仅 {len(candidate_ids)} 个，不足"
                task.finished_at = datetime.now()
                await session.commit()
        return 0

    async with async_session() as session:
        task = await session.get(SelectionTask, task_id)
        strategy = task.strategy if task else "blue_ocean"
        task.status = "scoring"
        task.progress_pct = 60
        await session.commit()

    async with async_session() as session:
        candidates = (await session.execute(
            select(SelectionCandidate).where(SelectionCandidate.task_id == task_id)
        )).scalars().all()

        taxonomy_rows = (await session.execute(select(ChildwearTaxonomy))).scalars().all()
        tax_map = {}
        for t in taxonomy_rows:
            tax_map[(t.category or "", t.age_range or "", t.season or "")] = t

        from jvlang.services.selection.season_calc import calc_season_fit
        from jvlang.services.selection.profit_calc import calc_profit
        from jvlang.services.selection.return_risk_calc import calc_effective_return_rate, calc_return_risk_score

        weights = STRATEGY_WEIGHTS.get(strategy, STRATEGY_WEIGHTS["blue_ocean"])

        scored = []
        for c in candidates:
            tax_key = ("", c.age_range or "", c.season or "")
            tax = tax_map.get(tax_key)
            today = datetime.now().date()

            dims = {}
            sales_growth = 0.0
            if c.sales_30d and c.sales_7d:
                sales_growth = min(1.0, (c.sales_30d or 0) / max(1, (c.sales_7d or 1) * 4) - 1)
            import math
            dims["trend_momentum"] = max(0, min(100, 50 + 50 * math.tanh(2 * sales_growth)))

            keyword_ratio = (c.keyword_search_index or 0) / max(1, c.online_products or 1)
            creators_score = max(0, 100 - (c.associated_creators or 0) * 5)
            dims["blue_ocean"] = round(0.5 * min(100, keyword_ratio * 200) + 0.5 * creators_score, 1)

            if tax and c.season:
                dims["season_fit"] = calc_season_fit(c.season, tax.peak_start_week, tax.peak_end_week, today)
            else:
                dims["season_fit"] = 60

            cost = float(c.cost_price or 0)
            sale = float(c.sale_price or c.estimated_price or 0)
            pricing_defaults = {"fee_rate": 0.05, "payment_fee": 0.006, "shipping_cost": 3.5, "post_return_rate": 0.15}
            profit_result = calc_profit(cost, sale, pricing_defaults)
            dims["profit_margin"] = profit_result["profit_margin"]
            dims["profit_potential"] = profit_result["score"]

            if c.safety_class == "A" and c.safety_label:
                dims["compliance_safety"] = 100
            elif c.safety_class in ("A", "B") and c.safety_label:
                dims["compliance_safety"] = 90
            elif c.safety_label:
                dims["compliance_safety"] = 60
            elif c.age_range == "0-3":
                dims["compliance_safety"] = 0
            else:
                dims["compliance_safety"] = 30

            dims["audience_match"] = 75

            base_rr = pricing_defaults["post_return_rate"]
            cat_rr = tax.base_return_rate if tax else 0.15
            eff_rr = calc_effective_return_rate(base_rr, c.age_range or "", cat_rr, c.raw_payload or "")
            dims["return_risk"] = round(calc_return_risk_score(eff_rr), 1)

            stability = 20
            stability += min(c.shop_age_years or 0, 5) * 6
            stability += min((c.shop_fans or 0) / 10000, 5) * 5
            if c.is_factory:
                stability += 20
            if c.industry_belt in ("湖州织里", "中山", "广州"):
                stability += 15
            dims["supply_stability"] = min(100, stability)

            rule_total = 0.0
            for k, w in weights.items():
                val = dims.get(k, 50)
                if k == "profit_potential":
                    val = dims.get("profit_potential", 50)
                rule_total += val * w

            filter_fn = HARD_FILTERS.get(strategy)
            if filter_fn and not filter_fn(dims):
                continue

            rejection_flags = []
            if c.age_range == "0-3" and c.safety_class != "A":
                rejection_flags.append("missing_a_class")
            if profit_result["profit_margin"] < 0:
                rejection_flags.append("negative_profit")
            if dims["season_fit"] == 0:
                rejection_flags.append("expired_season")

            if rejection_flags:
                rule_total = min(30, rule_total)

            scored.append((c, dims, round(rule_total, 1), profit_result, rejection_flags))

        scored.sort(key=lambda x: x[2], reverse=True)
        top50 = scored[:50]

        for rank, (c, dims, rule_total, profit_result, rejection_flags) in enumerate(top50, 1):
            ss = SelectionScore(
                task_id=task_id, candidate_id=c.id, strategy=strategy,
                total_score=rule_total, rule_score=rule_total, ai_adjustment=0,
                rank=rank, verdict=_verdict_from_score(rule_total),
                trend_momentum=dims.get("trend_momentum", 0),
                blue_ocean=dims.get("blue_ocean", 0),
                season_fit=dims.get("season_fit", 0),
                profit_potential=dims.get("profit_potential", 0),
                compliance_safety=dims.get("compliance_safety", 0),
                audience_match=dims.get("audience_match", 0),
                return_risk=dims.get("return_risk", 0),
                supply_stability=dims.get("supply_stability", 0),
                rejection_flags=json.dumps(rejection_flags),
                profit_breakdown=json.dumps(profit_result.get("breakdown", {})),
                dimension_details=json.dumps({k: {"score": v} for k, v in dims.items() if isinstance(v, (int, float))}),
                ai_reasoning="",
            )
            session.add(ss)

        qualified = [x for x in top50 if x[2] >= 60][:20]
        for rank, (c, dims, rule_total, profit_result, rejection_flags) in enumerate(qualified, 1):
            pass

        task = await session.get(SelectionTask, task_id)
        if task:
            task.status = "done"
            task.progress_pct = 100
            task.candidates_top_n = len(qualified)
            task.finished_at = datetime.now()
        await session.commit()

        return len(qualified)


def _verdict_from_score(score: float) -> str:
    if score >= 80:
        return "强推"
    if score >= 70:
        return "推荐"
    if score >= 60:
        return "可选"
    return "不推荐"
