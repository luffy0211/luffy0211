"""选品任务调度器 — 云端组并发 + Agent 组串行"""
import asyncio
import json
import logging
from datetime import datetime

from sqlalchemy import select
from jvlang.database import async_session
from jvlang.models import SelectionTask

logger = logging.getLogger(__name__)

CLOUD_PLATFORMS = ["3e3e", "1688", "chanmama"]
AGENT_PLATFORMS = ["tmall", "taobao", "pdd", "douyin", "xhs"]
AGENT_INTER_DELAY_SEC = 30


async def dispatch_task(task_id: int, platforms: list[str], task_input: dict) -> None:
    """主入口。创建任务后即调用，不阻塞 API 响应。"""
    async with async_session() as session:
        task = await session.get(SelectionTask, task_id)
        if not task:
            return
        task.status = "crawling"
        task.started_at = datetime.now()
        task.sources_attempted = json.dumps(platforms)
        await session.commit()

    cloud_jobs = [p for p in platforms if p in CLOUD_PLATFORMS]
    agent_jobs = [p for p in platforms if p in AGENT_PLATFORMS]

    try:
        cloud_results, agent_results = await asyncio.gather(
            _run_cloud_group(task_id, cloud_jobs),
            _run_agent_group(task_id, agent_jobs),
        )
    except Exception as e:
        logger.error(f"[dispatcher] task {task_id} dispatch error: {e}")
        await _mark_failed(task_id, str(e))
        return

    all_results = (cloud_results or []) + (agent_results or [])
    candidate_count = sum(len(r.get("items", [])) for r in all_results if isinstance(r, dict))

    async with async_session() as session:
        task = await session.get(SelectionTask, task_id)
        if task:
            succeeded = [r.get("source", "") for r in all_results if isinstance(r, dict) and not r.get("error")]
            failed = [r.get("source", "") for r in all_results if isinstance(r, dict) and r.get("error")]
            task.sources_succeeded = json.dumps(succeeded)
            task.sources_failed = json.dumps(failed)
            task.candidates_raw_count = candidate_count
            task.progress_pct = 55
            if candidate_count < 10:
                task.status = "failed"
                task.error_msg = "候选不足 10 个，请换平台或条件重试"
            else:
                task.status = "scoring"
            await session.commit()

    if candidate_count >= 10:
        from jvlang.services.selection.scorer import score_pipeline
        asyncio.create_task(score_pipeline(task_id, all_results))


async def _run_cloud_group(task_id: int, platforms: list[str]) -> list[dict]:
    if not platforms:
        return []
    coros = [_mock_crawl(task_id, p) for p in platforms]
    results = await asyncio.gather(*coros, return_exceptions=True)
    out = []
    for p, r in zip(platforms, results):
        if isinstance(r, Exception):
            out.append({"source": p, "error": str(r), "items": []})
        else:
            out.append(r)
    return out


async def _run_agent_group(task_id: int, platforms: list[str]) -> list[dict]:
    if not platforms:
        return []
    out = []
    for idx, p in enumerate(platforms):
        try:
            result = await _call_agent_rpc(task_id, p)
            out.append(result)
        except Exception as e:
            logger.warning(f"[dispatcher] agent {p} failed: {e}")
            out.append({"source": p, "error": str(e), "items": []})
        if idx < len(platforms) - 1:
            await asyncio.sleep(AGENT_INTER_DELAY_SEC)
    return out


async def _call_agent_rpc(task_id: int, platform: str) -> dict:
    """通过 agent_registry 的 WebSocket RPC 调用本地 Agent"""
    try:
        from jvlang.agent_registry import agent_registry, AgentNotConnected
        agent = agent_registry.get_any()
        rpc_method = f"do_{platform}_search"
        result = await agent.call(rpc_method, {"task_id": task_id}, timeout=60)
        return {"source": platform, "items": result if isinstance(result, list) else []}
    except AgentNotConnected:
        return {"source": platform, "error": "agent_offline", "items": []}
    except ImportError:
        return {"source": platform, "error": "agent_import_error", "items": []}
    except Exception as e:
        return {"source": platform, "error": str(e), "items": []}


async def _mock_crawl(task_id: int, platform: str) -> dict:
    """云端爬虫占位——后续接入真实 crawler 模块"""
    await asyncio.sleep(0.5)
    mock_items = []
    for i in range(10):
        mock_items.append({
            "source": platform,
            "source_item_id": f"{platform}_mock_{task_id}_{i}",
            "source_url": f"https://example.com/item/{i}",
            "title": f"童装套装 夏季 {platform} 款 #{i}",
            "main_image_url": f"https://example.com/img/{i}.jpg",
            "cost_price": 18.0 + i * 2,
            "sale_price": 59.0 + i * 5,
            "season": "夏",
            "age_range": "4-8",
            "gender": "unisex",
            "shop_name": f"{platform} 旗舰店",
            "shop_age_years": 3,
            "shop_fans": 5000,
            "is_factory": platform in ("1688", "3e3e"),
            "industry_belt": "湖州织里",
            "raw_payload": "{}",
        })
    return {"source": platform, "items": mock_items}


async def _mark_failed(task_id: int, error_msg: str):
    async with async_session() as session:
        task = await session.get(SelectionTask, task_id)
        if task:
            task.status = "failed"
            task.error_msg = error_msg
            task.finished_at = datetime.now()
            await session.commit()
