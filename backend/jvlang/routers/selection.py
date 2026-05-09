"""选品模块 REST API — 13 个端点"""
import asyncio
import json
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, func, desc

from jvlang.database import async_session
from jvlang.models import (
    SelectionTask, SelectionCandidate, SelectionScore, SelectionPick,
    ChildwearTaxonomy, User, Task, TaskItem,
)
from jvlang.routers.auth import get_current_user

router = APIRouter()

VALID_PLATFORMS = ["3e3e", "1688", "tmall", "taobao", "pdd", "douyin", "xhs", "chanmama"]
VALID_GENDERS = ["boy", "girl", "unisex", "male", "female"]
VALID_AGE_SEGMENTS = ["0-3", "4-8", "9-14", "xiao", "da"]
VALID_STRATEGIES = ["trend", "blue_ocean", "profit", "season", "new_arrival"]
VALID_SCHEDULE_TYPES = ["immediate", "once", "cron"]

STRATEGY_LABELS = {
    "trend": "趋势动能",
    "blue_ocean": "蓝海发现",
    "profit": "高利润优先",
    "season": "季节卡位",
    "new_arrival": "新品发现",
}

# concurrent in-flight phases
ACTIVE_STATUSES = ["pending", "crawling", "scoring", "llm_analyzing"]
MAX_CONCURRENT = 3


# ═══════════════════════════════════════════════════════════════
# Pydantic schemas
# ═══════════════════════════════════════════════════════════════

class CreateTaskBody(BaseModel):
    platforms: list[str] = Field(min_length=1, max_length=8)
    gender: str = "unisex"
    age_segment: str = "xiao"
    strategy: str = "blue_ocean"


class PickBody(BaseModel):
    candidate_id: int
    pick_note: str = ""


class ListingBody(BaseModel):
    target_platforms: list[str] = Field(min_length=1, max_length=10)
    schedule_type: str = "immediate"
    config: str = "{}"


class TaskOut(BaseModel):
    id: int
    user_id: int
    platforms: str
    gender: str
    age_segment: str
    strategy: str
    status: str
    error_msg: str
    progress_pct: int
    sources_attempted: str
    sources_succeeded: str
    sources_failed: str
    candidates_raw_count: int
    candidates_after_dedup: int
    candidates_after_filter: int
    candidates_top_n: int
    llm_calls_count: int
    llm_total_cost_rmb: float
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


class TaskListOut(BaseModel):
    total: int
    items: list[TaskOut]


class ScoreOut(BaseModel):
    id: int
    strategy: str
    total_score: float
    rule_score: float
    ai_adjustment: int
    rank: int
    verdict: str
    trend_momentum: float
    blue_ocean: float
    season_fit: float
    profit_potential: float
    compliance_safety: float
    audience_match: float
    return_risk: float
    supply_stability: float
    rejection_flags: str
    dimension_details: str
    profit_breakdown: str
    trend_chart_data: str
    ai_reasoning: str
    ai_key_strengths: str
    ai_key_warnings: str
    scorer_model: str
    scorer_version: str
    scored_at: datetime

    model_config = {"from_attributes": True}


class CandidateOut(BaseModel):
    id: int
    task_id: int
    source: str
    source_item_id: str
    source_url: str
    title: str
    main_image_url: str
    main_image_oss: str
    cost_price: Optional[float]
    sale_price: Optional[float]
    estimated_price: Optional[float]
    season: str
    age_range: str
    gender: str
    style: str
    material: str
    safety_class: str
    safety_label: bool
    shop_name: str
    shop_age_years: int
    shop_fans: int
    is_factory: bool
    industry_belt: str
    region: str
    sales_30d: Optional[int]
    sales_7d: Optional[int]
    review_count: Optional[int]
    rating_avg: Optional[float]
    associated_creators: Optional[int]
    associated_videos: Optional[int]
    keyword_search_index: Optional[float]
    online_products: Optional[int]
    listing_date: Optional[datetime]
    crawled_at: datetime

    model_config = {"from_attributes": True}


class CandidateWithScore(BaseModel):
    candidate: CandidateOut
    score: Optional[ScoreOut] = None


class CandidateDetail(BaseModel):
    candidate: CandidateOut
    score: Optional[ScoreOut] = None
    similar_sku_urls: list[str] = []


class PickOut(BaseModel):
    id: int
    user_id: int
    task_id: int
    candidate_id: int
    score_id: Optional[int]
    status: str
    product_id: Optional[int]
    pick_note: str
    needs_detail_fetch: bool
    detail_fetched_at: Optional[datetime]
    picked_at: datetime
    listing_triggered_at: Optional[datetime]
    archived_at: Optional[datetime]
    # joined
    title: str = ""
    main_image_url: str = ""
    shop_name: str = ""
    cost_price: Optional[float] = None
    sale_price: Optional[float] = None
    platform: str = ""
    total_score: Optional[float] = None

    model_config = {"from_attributes": True}


class PickListOut(BaseModel):
    total: int
    items: list[PickOut]


class TaxonomyOut(BaseModel):
    data: list[dict]


class StatsOut(BaseModel):
    total_tasks: int
    active_tasks: int
    done_tasks: int
    total_picks: int
    picks_this_week: int
    candidates_seen: int


# ═══════════════════════════════════════════════════════════════
# 1. POST /tasks — create selection task
# ═══════════════════════════════════════════════════════════════

@router.post("/tasks", response_model=TaskOut, status_code=201)
async def create_task(
    request: Request,
    body: CreateTaskBody,
    user: User = Depends(get_current_user),
):
    # validate
    invalid_platforms = [p for p in body.platforms if p not in VALID_PLATFORMS]
    if invalid_platforms:
        raise HTTPException(400, f"不支持的平台: {invalid_platforms}")
    if body.gender not in VALID_GENDERS:
        raise HTTPException(400, f"性别参数非法，可选: {VALID_GENDERS}")
    if body.age_segment not in VALID_AGE_SEGMENTS:
        raise HTTPException(400, f"年龄段参数非法，可选: {VALID_AGE_SEGMENTS}")
    if body.strategy not in VALID_STRATEGIES:
        raise HTTPException(400, f"策略参数非法，可选: {VALID_STRATEGIES}")

    async with async_session() as session:
        # concurrency guard
        active_count = (await session.execute(
            select(func.count(SelectionTask.id))
            .where(SelectionTask.user_id == user.id, SelectionTask.status.in_(ACTIVE_STATUSES))
        )).scalar() or 0
        if active_count >= MAX_CONCURRENT:
            raise HTTPException(429, f"你已有 {active_count} 个进行中的任务，最多同时 {MAX_CONCURRENT} 个，请等待完成后再提交")

        task = SelectionTask(
            user_id=user.id,
            platforms=json.dumps(body.platforms, ensure_ascii=False),
            gender=body.gender,
            age_segment=body.age_segment,
            strategy=body.strategy,
            status="pending",
        )
        session.add(task)
        await session.commit()
        await session.refresh(task)

    # dispatch in background (non-blocking)
    task_input = {
        "gender": body.gender,
        "age_segment": body.age_segment,
        "strategy": body.strategy,
    }
    from jvlang.services.selection.dispatcher import dispatch_task
    asyncio.create_task(dispatch_task(task.id, body.platforms, task_input))

    return task


# ═══════════════════════════════════════════════════════════════
# 2. GET /tasks — list selection tasks (paginated)
# ═══════════════════════════════════════════════════════════════

@router.get("/tasks", response_model=TaskListOut)
async def list_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str = Query(""),
    strategy: str = Query(""),
    user: User = Depends(get_current_user),
):
    async with async_session() as session:
        query = select(SelectionTask).where(SelectionTask.user_id == user.id)
        count_q = select(func.count(SelectionTask.id)).where(SelectionTask.user_id == user.id)

        if status:
            query = query.where(SelectionTask.status == status)
            count_q = count_q.where(SelectionTask.status == status)
        if strategy:
            query = query.where(SelectionTask.strategy == strategy)
            count_q = count_q.where(SelectionTask.strategy == strategy)

        total = (await session.execute(count_q)).scalar() or 0
        rows = (await session.execute(
            query.order_by(desc(SelectionTask.created_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )).scalars().all()

    return TaskListOut(total=total, items=list(rows))


# ═══════════════════════════════════════════════════════════════
# 3. GET /tasks/{task_id} — task detail
# ═══════════════════════════════════════════════════════════════

@router.get("/tasks/{task_id}", response_model=TaskOut)
async def get_task(
    task_id: int,
    user: User = Depends(get_current_user),
):
    async with async_session() as session:
        task = await session.get(SelectionTask, task_id)
        if not task or task.user_id != user.id:
            raise HTTPException(404, "任务不存在")
    return task


# ═══════════════════════════════════════════════════════════════
# 4. DELETE /tasks/{task_id} — delete task
# ═══════════════════════════════════════════════════════════════

@router.delete("/tasks/{task_id}")
async def delete_task(
    task_id: int,
    user: User = Depends(get_current_user),
):
    async with async_session() as session:
        task = await session.get(SelectionTask, task_id)
        if not task or task.user_id != user.id:
            raise HTTPException(404, "任务不存在")
        if task.status in ACTIVE_STATUSES:
            raise HTTPException(400, "任务正在执行中，无法删除")

        # cascade: delete scores -> candidates -> task
        candidate_ids = [row[0] for row in (await session.execute(
            select(SelectionCandidate.id).where(SelectionCandidate.task_id == task_id)
        )).fetchall()]

        from sqlalchemy import delete as sa_delete
        if candidate_ids:
            await session.execute(sa_delete(SelectionScore).where(SelectionScore.task_id == task_id))
            await session.execute(sa_delete(SelectionCandidate).where(SelectionCandidate.task_id == task_id))
            # cleanup picks that reference these candidates
            await session.execute(
                sa_delete(SelectionPick).where(SelectionPick.candidate_id.in_(candidate_ids), SelectionPick.status == "picked")
            )
        await session.delete(task)
        await session.commit()

    return {"message": "已删除"}


# ═══════════════════════════════════════════════════════════════
# 5. GET /tasks/{task_id}/candidates — top 20 with scores
# ═══════════════════════════════════════════════════════════════

@router.get("/tasks/{task_id}/candidates")
async def get_task_candidates(
    task_id: int,
    limit: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
):
    async with async_session() as session:
        task = await session.get(SelectionTask, task_id)
        if not task or task.user_id != user.id:
            raise HTTPException(404, "任务不存在")

        # candidates ranked by score (desc total_score)
        rows = (await session.execute(
            select(SelectionCandidate, SelectionScore)
            .join(SelectionScore, SelectionScore.candidate_id == SelectionCandidate.id, isouter=True)
            .where(SelectionCandidate.task_id == task_id)
            .order_by(SelectionScore.total_score.desc().nullslast())
            .limit(limit)
        )).all()

        results = []
        for cand, score in rows:
            results.append({
                "candidate": CandidateOut.model_validate(cand),
                "score": ScoreOut.model_validate(score) if score else None,
            })

    return {"task_id": task_id, "total": len(results), "items": results}


# ═══════════════════════════════════════════════════════════════
# 6. GET /candidates/{candidate_id} — candidate detail
# ═══════════════════════════════════════════════════════════════

@router.get("/candidates/{candidate_id}")
async def get_candidate_detail(
    candidate_id: int,
    user: User = Depends(get_current_user),
):
    async with async_session() as session:
        cand = await session.get(SelectionCandidate, candidate_id)
        if not cand:
            raise HTTPException(404, "候选商品不存在")

        # verify ownership via task
        task = await session.get(SelectionTask, cand.task_id)
        if not task or task.user_id != user.id:
            raise HTTPException(404, "候选商品不存在")

        # score
        score = (await session.execute(
            select(SelectionScore).where(SelectionScore.candidate_id == candidate_id)
        )).scalars().first()

        # similar SKU URLs from detail_image_urls
        similar_urls = []
        if cand.detail_image_urls and cand.detail_image_urls not in ("[]", ""):
            try:
                similar_urls = json.loads(cand.detail_image_urls)
            except (json.JSONDecodeError, TypeError):
                pass

    return CandidateDetail(
        candidate=CandidateOut.model_validate(cand),
        score=ScoreOut.model_validate(score) if score else None,
        similar_sku_urls=similar_urls,
    )


# ═══════════════════════════════════════════════════════════════
# 7. POST /picks — pick candidate to pool
# ═══════════════════════════════════════════════════════════════

@router.post("/picks", status_code=201)
async def create_pick(
    body: PickBody,
    user: User = Depends(get_current_user),
):
    if body.candidate_id <= 0:
        raise HTTPException(400, "candidate_id 无效")

    async with async_session() as session:
        cand = await session.get(SelectionCandidate, body.candidate_id)
        if not cand:
            raise HTTPException(404, "候选商品不存在")
        task = await session.get(SelectionTask, cand.task_id)
        if not task or task.user_id != user.id:
            raise HTTPException(404, "候选商品不存在")

    from jvlang.services.selection.pick_handler import create_pick as do_create_pick
    try:
        result = await do_create_pick(user.id, body.candidate_id, body.pick_note)
    except ValueError as e:
        raise HTTPException(400, str(e))

    return result


# ═══════════════════════════════════════════════════════════════
# 8. GET /picks — list picks (paginated)
# ═══════════════════════════════════════════════════════════════

@router.get("/picks", response_model=PickListOut)
async def list_picks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str = Query("", description="picked / archived"),
    user: User = Depends(get_current_user),
):
    async with async_session() as session:
        base_cond = SelectionPick.user_id == user.id
        query = (
            select(
                SelectionPick,
                SelectionCandidate.title,
                SelectionCandidate.main_image_url,
                SelectionCandidate.shop_name,
                SelectionCandidate.cost_price,
                SelectionCandidate.sale_price,
                SelectionCandidate.source,
                SelectionScore.total_score,
            )
            .join(SelectionCandidate, SelectionCandidate.id == SelectionPick.candidate_id, isouter=True)
            .join(SelectionScore, SelectionScore.candidate_id == SelectionPick.candidate_id, isouter=True)
            .where(base_cond)
        )
        count_q = select(func.count(SelectionPick.id)).where(base_cond)

        if status:
            query = query.where(SelectionPick.status == status)
            count_q = count_q.where(SelectionPick.status == status)

        total = (await session.execute(count_q)).scalar() or 0

        rows = (await session.execute(
            query.order_by(desc(SelectionPick.picked_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )).all()

        items = []
        for row in rows:
            pick, title, img, shop, cost, sale, src, score = row
            p = PickOut.model_validate(pick)
            p.title = title or ""
            p.main_image_url = img or ""
            p.shop_name = shop or ""
            p.cost_price = cost
            p.sale_price = sale
            p.platform = src or ""
            p.total_score = score
            items.append(p)

    return PickListOut(total=total, items=items)


# ═══════════════════════════════════════════════════════════════
# 9. DELETE /picks/{pick_id} — archive pick
# ═══════════════════════════════════════════════════════════════

@router.delete("/picks/{pick_id}")
async def archive_pick(
    pick_id: int,
    user: User = Depends(get_current_user),
):
    async with async_session() as session:
        pick = await session.get(SelectionPick, pick_id)
        if not pick or pick.user_id != user.id:
            raise HTTPException(404, "pick 不存在")
        if pick.status == "archived":
            raise HTTPException(400, "已归档，无需重复操作")

        pick.status = "archived"
        pick.archived_at = datetime.now()
        await session.commit()

    return {"message": "已归档"}


# ═══════════════════════════════════════════════════════════════
# 10. POST /picks/{pick_id}/refetch — refetch detail
# ═══════════════════════════════════════════════════════════════

@router.post("/picks/{pick_id}/refetch")
async def refetch_pick(
    pick_id: int,
    user: User = Depends(get_current_user),
):
    async with async_session() as session:
        pick = await session.get(SelectionPick, pick_id)
        if not pick or pick.user_id != user.id:
            raise HTTPException(404, "pick 不存在")
        if pick.status == "archived":
            raise HTTPException(400, "已归档的 pick 无法补抓")
        if pick.status == "fetching":
            raise HTTPException(400, "正在补抓中，请等待")

    from jvlang.services.selection.pick_handler import refetch_pick_detail
    try:
        result = await refetch_pick_detail(pick_id)
    except ValueError as e:
        raise HTTPException(400, str(e))

    return result


# ═══════════════════════════════════════════════════════════════
# 11. POST /picks/{pick_id}/listing — trigger listing
# ═══════════════════════════════════════════════════════════════

@router.post("/picks/{pick_id}/listing", status_code=201)
async def trigger_listing(
    pick_id: int,
    body: ListingBody,
    user: User = Depends(get_current_user),
):
    if body.schedule_type not in VALID_SCHEDULE_TYPES:
        raise HTTPException(400, f"schedule_type 非法，可选: {VALID_SCHEDULE_TYPES}")

    async with async_session() as session:
        pick = await session.get(SelectionPick, pick_id)
        if not pick or pick.user_id != user.id:
            raise HTTPException(404, "pick 不存在")
        if not pick.product_id:
            raise HTTPException(400, "该 pick 未关联商品，请先补抓详情")
        if pick.status == "archived":
            raise HTTPException(400, "已归档的 pick 无法上架")

        # create Task of type "upload" with TaskItems for each target platform
        task = Task(
            user_id=user.id,
            type="upload",
            status="pending",
            schedule_type=body.schedule_type,
            config_json=json.dumps({
                "platforms": body.target_platforms,
                "selection_pick_id": pick_id,
                "custom_config": body.config,
            }, ensure_ascii=False),
        )
        session.add(task)
        await session.flush()

        for platform in body.target_platforms:
            item = TaskItem(
                task_id=task.id,
                product_id=pick.product_id,
                platform=platform,
                status="pending",
            )
            session.add(item)

        pick.status = "listing"
        pick.listing_triggered_at = datetime.now()
        await session.commit()
        await session.refresh(task)

        task_data = {
            "id": task.id,
            "type": task.type,
            "status": task.status,
            "schedule_type": task.schedule_type,
            "created_at": task.created_at.isoformat() if task.created_at else "",
            "platforms": body.target_platforms,
            "product_id": pick.product_id,
        }

    # trigger immediate execution
    if body.schedule_type == "immediate":
        from jvlang.services.task_executor import execute_task_background
        execute_task_background(task.id)
    elif body.schedule_type == "once":
        from jvlang.services.scheduler_service import schedule_once
        schedule_once(task.id, None)  # scheduled_at from config if needed
    elif body.schedule_type == "cron":
        try:
            config_dict = json.loads(body.config) if body.config else {}
            cron_expr = config_dict.get("cron_expr", "")
            if cron_expr:
                from jvlang.services.scheduler_service import schedule_cron
                schedule_cron(task.id, cron_expr)
        except (json.JSONDecodeError, TypeError):
            pass

    return {"task": task_data, "message": "上架任务已创建"}


# ═══════════════════════════════════════════════════════════════
# 12. GET /taxonomy — taxonomy data (public, no auth)
# ═══════════════════════════════════════════════════════════════

@router.get("/taxonomy")
async def get_taxonomy():
    async with async_session() as session:
        rows = (await session.execute(
            select(ChildwearTaxonomy).order_by(ChildwearTaxonomy.category, ChildwearTaxonomy.season)
        )).scalars().all()

        data = []
        for t in rows:
            data.append({
                "id": t.id,
                "category": t.category,
                "season": t.season,
                "age_range": t.age_range,
                "peak_start_week": t.peak_start_week,
                "peak_end_week": t.peak_end_week,
                "end_window_weeks": t.end_window_weeks,
                "base_return_rate": t.base_return_rate,
                "required_safety_class": t.required_safety_class,
                "typical_cost_low": t.typical_cost_low,
                "typical_cost_high": t.typical_cost_high,
                "typical_sale_low": t.typical_sale_low,
                "typical_sale_high": t.typical_sale_high,
                "notes": t.notes,
            })

    return {"data": data}


# ═══════════════════════════════════════════════════════════════
# 13. GET /stats — user stats
# ═══════════════════════════════════════════════════════════════

@router.get("/stats", response_model=StatsOut)
async def get_stats(user: User = Depends(get_current_user)):
    async with async_session() as session:
        # task counts
        total_tasks = (await session.execute(
            select(func.count(SelectionTask.id)).where(SelectionTask.user_id == user.id)
        )).scalar() or 0

        active_tasks = (await session.execute(
            select(func.count(SelectionTask.id))
            .where(SelectionTask.user_id == user.id, SelectionTask.status.in_(ACTIVE_STATUSES))
        )).scalar() or 0

        done_tasks = (await session.execute(
            select(func.count(SelectionTask.id))
            .where(SelectionTask.user_id == user.id, SelectionTask.status == "done")
        )).scalar() or 0

        # picks
        total_picks = (await session.execute(
            select(func.count(SelectionPick.id)).where(SelectionPick.user_id == user.id)
        )).scalar() or 0

        week_ago = datetime.now() - timedelta(days=7)
        picks_this_week = (await session.execute(
            select(func.count(SelectionPick.id))
            .where(SelectionPick.user_id == user.id, SelectionPick.picked_at >= week_ago)
        )).scalar() or 0

        # candidates seen (total across all user's tasks)
        candidates_seen = (await session.execute(
            select(func.count(SelectionCandidate.id))
            .join(SelectionTask, SelectionTask.id == SelectionCandidate.task_id)
            .where(SelectionTask.user_id == user.id)
        )).scalar() or 0

    return StatsOut(
        total_tasks=total_tasks,
        active_tasks=active_tasks,
        done_tasks=done_tasks,
        total_picks=total_picks,
        picks_this_week=picks_this_week,
        candidates_seen=candidates_seen,
    )
