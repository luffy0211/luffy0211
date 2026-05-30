"""LLM 综合分析 pipeline（占位——后续接入 llm_router）"""
import logging
logger = logging.getLogger(__name__)


async def llm_analyze_candidates(task_id: int, candidate_ids: list[int]) -> None:
    """对 top 50 候选做 LLM 深度分析。当前为占位实现，后续接入 llm_router。"""
    logger.info(f"[llm_pipeline] task {task_id}: {len(candidate_ids)} candidates pending LLM analysis")
    pass
