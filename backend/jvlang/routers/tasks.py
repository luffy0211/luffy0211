import json
from typing import Optional
from datetime import datetime
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy import select, func, desc
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field
from jvlang.database import get_db
from jvlang.models import Task, TaskItem, Product, User, ShopAccount, LoginState
from jvlang.routers.auth import get_current_user
from jvlang.services.capability_service import get_limit, require_feature, require_platform, require_platforms
from jvlang.services.login_state_service import canonical_shop_platform, is_supported_capability

router = APIRouter(dependencies=[Depends(get_current_user)])

# 单次任务输入硬上限 — 防 DoS / 撑爆 SQLite
MAX_URLS_PER_CRAWL = 200
MAX_PRODUCTS_PER_UPLOAD = 200
MAX_PLATFORMS_PER_UPLOAD = 10
MAX_URL_LENGTH = 2000


class TaskItemOut(BaseModel):
    id: int
    product_id: Optional[int]
    platform: str
    url: str
    status: str
    error_msg: str

    model_config = {"from_attributes": True}


class TaskOut(BaseModel):
    id: int
    type: str
    status: str
    schedule_type: str
    cron_expr: str
    scheduled_at: Optional[datetime]
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
    config_json: str
    result_json: str
    created_at: datetime
    items: list[TaskItemOut] = []

    model_config = {"from_attributes": True}


class TaskListOut(BaseModel):
    total: int
    items: list[TaskOut]


class CrawlTaskCreate(BaseModel):
    urls: list[str] = Field(max_length=MAX_URLS_PER_CRAWL)
    source: str = Field(default="", max_length=20)
    browser_mode: str = Field(default="foreground", max_length=20)
    schedule_type: str = Field(default="immediate", max_length=20)
    cron_expr: str = Field(default="", max_length=100)
    scheduled_at: Optional[datetime] = None


class UploadTaskCreate(BaseModel):
    product_ids: list[int] = Field(max_length=MAX_PRODUCTS_PER_UPLOAD)
    platforms: list[str] = Field(max_length=MAX_PLATFORMS_PER_UPLOAD)
    account_ids: Optional[dict[str, int]] = None
    browser_mode: str = Field(default="foreground", max_length=20)
    workflow_source: str = Field(default="", max_length=20)
    auto_pricing: Optional[bool] = None
    auto_title: Optional[bool] = None
    schedule_type: str = Field(default="immediate", max_length=20)
    cron_expr: str = Field(default="", max_length=100)
    scheduled_at: Optional[datetime] = None
    manual_prices: Optional[dict] = None  # {"platform_code": {"account_id": {"80": 59, ...}}}


def _account_id_for_platform(account_ids: dict[str, int] | None, platform: str) -> int | None:
    if not account_ids:
        return None
    return account_ids.get(platform) or account_ids.get(canonical_shop_platform(platform))


def _normalize_crawl_source(source: str) -> str:
    value = (source or "").strip()
    return "" if value == "auto" else value


def _crawl_collect_login_platform(source: str, urls: list[str]) -> str:
    if source in {"3e3e", "taobao", "tmall"}:
        return "taobao" if source == "tmall" else source
    if source:
        return ""
    lowered = [str(url or "").lower() for url in urls]
    if any("3e3e" in url for url in lowered):
        return "3e3e"
    if any("tmall" in url or "taobao" in url for url in lowered):
        return "taobao"
    return ""


async def _require_active_collect_login(
    db: AsyncSession,
    user: User,
    *,
    platform: str,
) -> ShopAccount:
    canonical_platform = canonical_shop_platform(platform)
    result = await db.execute(
        select(ShopAccount)
        .join(LoginState, LoginState.shop_account_id == ShopAccount.id)
        .where(
            LoginState.user_id == user.id,
            LoginState.platform_code == canonical_platform,
            LoginState.capability == "collect",
            LoginState.login_status == "active",
            LoginState.agent_id != "",
            ShopAccount.user_id == user.id,
            ShopAccount.platform_code == canonical_platform,
            ShopAccount.status == "active",
        )
        .order_by(LoginState.updated_at.desc())
        .limit(1)
    )
    account = result.scalars().first()
    if account is None:
        raise HTTPException(400, f"{platform} 未登录，请先在账号管理中登录采集账号")
    return account


async def _require_active_account_capability(
    db: AsyncSession,
    user: User,
    *,
    platform: str,
    account_id: int | None,
    capability: str,
) -> ShopAccount:
    if not account_id or account_id <= 0:
        raise HTTPException(400, f"请选择已登录的 {platform} 店铺账号")
    canonical_platform = canonical_shop_platform(platform)
    account = await db.get(ShopAccount, account_id)
    if not account or account.user_id != user.id:
        raise HTTPException(403, f"店铺账号不存在或无权操作: {account_id}")
    if (account.status or "active") != "active":
        raise HTTPException(400, f"店铺账号已停用: {account.account_name}")
    if canonical_shop_platform(account.platform_code) != canonical_platform:
        raise HTTPException(400, f"店铺账号与平台不匹配: {platform}")
    if not is_supported_capability(account.platform_code, capability):
        raise HTTPException(400, f"该平台账号不支持 {capability}: {platform}")

    result = await db.execute(
        select(LoginState).where(
            LoginState.user_id == user.id,
            LoginState.shop_account_id == account.id,
            LoginState.platform_code == canonical_shop_platform(account.platform_code),
            LoginState.capability == capability,
            LoginState.login_status == "active",
            LoginState.agent_id != "",
        ).order_by(LoginState.updated_at.desc())
    )
    if not result.scalars().first():
        raise HTTPException(400, f"{platform} 店铺未登录，请先在账号管理完成 {capability} 登录")
    return account


@router.get("", response_model=TaskListOut)
async def list_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    type: str = Query("", description="任务类型: crawl/upload"),
    status: str = Query("", description="状态筛选"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(Task).options(selectinload(Task.items)).where(Task.user_id == user.id)
    count_query = select(func.count(Task.id)).where(Task.user_id == user.id)

    if type:
        query = query.where(Task.type == type)
        count_query = count_query.where(Task.type == type)
    if status:
        query = query.where(Task.status == status)
        count_query = count_query.where(Task.status == status)

    total = (await db.execute(count_query)).scalar() or 0
    items = (
        await db.execute(
            query.order_by(desc(Task.created_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().unique().all()

    return TaskListOut(total=total, items=items)


class BatchDeleteRequest(BaseModel):
    ids: list[int] = Field(max_length=200)


@router.delete("")
async def batch_delete_tasks(
    body: BatchDeleteRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """批量删除任务。采集任务的关联商品一并删除（含 OSS 图片）。"""
    if not body.ids:
        raise HTTPException(400, "ids 不能为空")

    from sqlalchemy import delete as sa_delete

    # 校验所有权
    result = await db.execute(
        select(Task.id, Task.type).where(Task.id.in_(body.ids), Task.user_id == user.id)
    )
    rows = result.fetchall()
    if len(rows) != len(body.ids):
        raise HTTPException(403, "部分任务不存在或无权操作")

    crawl_task_ids = [row[0] for row in rows if row[1] == "crawl"]

    if crawl_task_ids:
        # 查 crawl 任务关联的 product_id 用于删 OSS 图片
        from jvlang.routers.products import _cleanup_oss_images
        prod_result = await db.execute(
            select(Product.id, Product.oss_image_urls).where(
                TaskItem.task_id.in_(crawl_task_ids),
                TaskItem.product_id == Product.id,
            )
        )
        for pid, oss_urls in prod_result.fetchall():
            _cleanup_oss_images(oss_urls)

        # 删 crawl 任务的关联商品
        await db.execute(
            sa_delete(Product).where(
                Product.id.in_(
                    select(TaskItem.product_id).where(
                        TaskItem.task_id.in_(crawl_task_ids),
                        TaskItem.product_id.isnot(None),
                    )
                )
            )
        )

    # 删 TaskItem + Task
    await db.execute(sa_delete(TaskItem).where(TaskItem.task_id.in_(body.ids)))
    await db.execute(sa_delete(Task).where(Task.id.in_(body.ids)))
    await db.commit()

    return {"message": f"已删除 {len(rows)} 个任务"}


class TrackingExportCreate(BaseModel):
    schedule_type: str = "immediate"
    cron_expr: str = ""
    scheduled_at: Optional[datetime] = None
    account_id: Optional[int] = None
    account_name: str = ""
    browser_mode: str = "foreground"


@router.post("/tracking-export", response_model=TaskOut)
async def tracking_export(
    body: TrackingExportCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """导出抖店物流单号 — 支持立即/定时/周期执行"""
    await require_feature(db, user, "tasks.tracking_export")
    await require_platform(db, user, "doudian", "after_sale")
    account = await _require_active_account_capability(
        db,
        user,
        platform="doudian",
        account_id=body.account_id,
        capability="after_sale",
    )
    task = Task(
        user_id=user.id,
        type="tracking-export",
        status="pending",
        schedule_type=body.schedule_type,
        cron_expr=body.cron_expr,
        scheduled_at=body.scheduled_at,
        config_json=json.dumps({
            "account_id": account.id,
            "account_name": account.account_name,
            "browser_mode": "hidden" if body.browser_mode == "hidden" else "foreground",
        }, ensure_ascii=False),
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    if body.schedule_type == "immediate":
        from jvlang.services.task_executor import execute_task_background
        execute_task_background(task.id)
    elif body.schedule_type == "once" and body.scheduled_at:
        from jvlang.services.scheduler_service import schedule_once
        schedule_once(task.id, body.scheduled_at)
    elif body.schedule_type == "cron" and body.cron_expr:
        from jvlang.services.scheduler_service import schedule_cron
        schedule_cron(task.id, body.cron_expr)

    result_obj = await db.execute(
        select(Task).options(selectinload(Task.items)).where(Task.id == task.id)
    )
    return result_obj.scalars().first()


@router.post("/tracking-export-unmarked", response_model=TaskOut)
async def tracking_export_unmarked(
    body: TrackingExportCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """导出已发货退款物流单号，不影响原物流导出任务。"""
    await require_feature(db, user, "tasks.tracking_export")
    await require_platform(db, user, "doudian", "after_sale")
    account = await _require_active_account_capability(
        db,
        user,
        platform="doudian",
        account_id=body.account_id,
        capability="after_sale",
    )
    task = Task(
        user_id=user.id,
        type="tracking-export-unmarked",
        status="pending",
        schedule_type=body.schedule_type,
        cron_expr=body.cron_expr,
        scheduled_at=body.scheduled_at,
        config_json=json.dumps({
            "account_id": account.id,
            "account_name": account.account_name,
            "browser_mode": "hidden" if body.browser_mode == "hidden" else "foreground",
        }, ensure_ascii=False),
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    if body.schedule_type == "immediate":
        from jvlang.services.task_executor import execute_task_background
        execute_task_background(task.id)
    elif body.schedule_type == "once" and body.scheduled_at:
        from jvlang.services.scheduler_service import schedule_once
        schedule_once(task.id, body.scheduled_at)
    elif body.schedule_type == "cron" and body.cron_expr:
        from jvlang.services.scheduler_service import schedule_cron
        schedule_cron(task.id, body.cron_expr)

    result_obj = await db.execute(
        select(Task).options(selectinload(Task.items)).where(Task.id == task.id)
    )
    return result_obj.scalars().first()


class AfterSaleQueryCreate(BaseModel):
    keywords: list[str] = []
    schedule_type: str = "immediate"
    cron_expr: str = ""
    scheduled_at: Optional[datetime] = None
    account_id: Optional[int] = None
    account_name: str = ""
    browser_mode: str = "foreground"


@router.post("/after-sale-query", response_model=TaskOut)
async def after_sale_query(
    body: AfterSaleQueryCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """抖店售后工作台查询 — 待商家收货订单关键字匹配"""
    await require_feature(db, user, "tasks.after_sale_query")
    await require_platform(db, user, "doudian", "after_sale")
    account = await _require_active_account_capability(
        db,
        user,
        platform="doudian",
        account_id=body.account_id,
        capability="after_sale",
    )
    task = Task(
        user_id=user.id,
        type="after-sale-query",
        status="pending",
        schedule_type=body.schedule_type,
        cron_expr=body.cron_expr,
        scheduled_at=body.scheduled_at,
        config_json=json.dumps({
            "keywords": body.keywords,
            "account_id": account.id,
            "account_name": account.account_name,
            "browser_mode": "hidden" if body.browser_mode == "hidden" else "foreground",
        }, ensure_ascii=False),
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    if body.schedule_type == "immediate":
        from jvlang.services.task_executor import execute_task_background
        execute_task_background(task.id)
    elif body.schedule_type == "once" and body.scheduled_at:
        from jvlang.services.scheduler_service import schedule_once
        schedule_once(task.id, body.scheduled_at)
    elif body.schedule_type == "cron" and body.cron_expr:
        from jvlang.services.scheduler_service import schedule_cron
        schedule_cron(task.id, body.cron_expr)

    result_obj = await db.execute(
        select(Task).options(selectinload(Task.items)).where(Task.id == task.id)
    )
    return result_obj.scalars().first()


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(task_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(
        select(Task).options(selectinload(Task.items)).where(Task.id == task_id)
    )
    task = result.scalars().first()
    if not task or task.user_id != user.id:
        raise HTTPException(404, "任务不存在")
    return task


@router.post("/crawl", response_model=TaskOut)
async def create_crawl_task(body: CrawlTaskCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await require_feature(db, user, "tasks.crawl")
    source = _normalize_crawl_source(body.source)
    if source:
        await require_platform(db, user, source, "collect")
    collect_platform = _crawl_collect_login_platform(source, body.urls)
    collect_account: ShopAccount | None = None
    if collect_platform:
        await require_platform(db, user, collect_platform, "collect")
        collect_account = await _require_active_collect_login(db, user, platform=collect_platform)
    max_urls = await get_limit(db, user, "tasks.crawl.max_urls", MAX_URLS_PER_CRAWL)
    if len(body.urls) > max_urls:
        raise HTTPException(400, f"URL 数量超过当前客户项目上限：{max_urls}")
    # URL 单条长度防爆 + 调度类型白名单
    if any(len(u) > MAX_URL_LENGTH for u in body.urls):
        raise HTTPException(400, f"URL 长度超过 {MAX_URL_LENGTH} 字符")
    if body.schedule_type not in ("immediate", "once", "cron"):
        raise HTTPException(400, "schedule_type 非法")

    config = {
        "source": source,
        "browser_mode": "hidden" if body.browser_mode == "hidden" else "foreground",
    }
    if collect_account:
        config.update({
            "collect_platform": collect_platform,
            "collect_shop_account_id": collect_account.id,
            "collect_account_name": collect_account.account_name,
        })

    task = Task(
        user_id=user.id,
        type="crawl",
        status="pending",
        schedule_type=body.schedule_type,
        cron_expr=body.cron_expr,
        scheduled_at=body.scheduled_at,
        config_json=json.dumps(config, ensure_ascii=False),
    )
    for url in body.urls:
        task.items.append(TaskItem(url=url, status="pending"))
    db.add(task)
    await db.commit()

    result = await db.execute(
        select(Task).options(selectinload(Task.items)).where(Task.id == task.id)
    )
    task = result.scalars().first()

    if body.schedule_type == "immediate":
        from jvlang.services.task_executor import execute_task_background
        execute_task_background(task.id)
    elif body.schedule_type == "once" and body.scheduled_at:
        from jvlang.services.scheduler_service import schedule_once
        schedule_once(task.id, body.scheduled_at)
    elif body.schedule_type == "cron" and body.cron_expr:
        from jvlang.services.scheduler_service import schedule_cron
        schedule_cron(task.id, body.cron_expr)

    return task


@router.post("/upload", response_model=TaskOut)
async def create_upload_task(body: UploadTaskCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await require_feature(db, user, "tasks.upload")
    if not body.platforms:
        raise HTTPException(400, "请选择至少一个上架平台")
    await require_platforms(db, user, body.platforms, "listing")
    max_products = await get_limit(db, user, "tasks.upload.max_products", MAX_PRODUCTS_PER_UPLOAD)
    max_platforms = await get_limit(db, user, "tasks.upload.max_platforms", MAX_PLATFORMS_PER_UPLOAD)
    if len(body.product_ids) > max_products:
        raise HTTPException(400, f"商品数量超过当前客户项目上限：{max_products}")
    if len(body.platforms) > max_platforms:
        raise HTTPException(400, f"平台数量超过当前客户项目上限：{max_platforms}")
    if body.schedule_type not in ("immediate", "once", "cron"):
        raise HTTPException(400, "schedule_type 非法")
    # Validate all product_ids belong to the current user
    if body.product_ids:
        result = await db.execute(
            select(Product.id).where(Product.id.in_(body.product_ids), Product.user_id == user.id)
        )
        owned_ids = {row[0] for row in result.fetchall()}
        missing = set(body.product_ids) - owned_ids
        if missing:
            raise HTTPException(403, f"商品不存在或无权操作: {missing}")

    platform_set = {canonical_shop_platform(p) for p in body.platforms}
    account_ids_payload = body.account_ids or {}
    for platform in account_ids_payload:
        canonical_platform = canonical_shop_platform(platform)
        if canonical_platform not in platform_set:
            raise HTTPException(400, f"账号平台不在本次上架平台中: {platform}")

    validated_account_ids: dict[str, int] = {}
    for platform in body.platforms:
        account = await _require_active_account_capability(
            db,
            user,
            platform=platform,
            account_id=_account_id_for_platform(account_ids_payload, platform),
            capability="listing",
        )
        validated_account_ids[platform] = account.id

    config = {
        "platforms": body.platforms,
        "browser_mode": "hidden" if body.browser_mode == "hidden" else "foreground",
        "account_ids": validated_account_ids,
    }
    workflow_source = body.workflow_source
    if not workflow_source and body.auto_pricing is False and body.auto_title is False:
        workflow_source = "hot"
    if workflow_source:
        config["workflow_source"] = workflow_source
    if body.manual_prices:
        config["manual_prices"] = body.manual_prices
    task = Task(
        user_id=user.id,
        type="upload",
        status="pending",
        schedule_type=body.schedule_type,
        cron_expr=body.cron_expr,
        scheduled_at=body.scheduled_at,
        config_json=json.dumps(config, ensure_ascii=False),
    )
    for pid in body.product_ids:
        for platform in body.platforms:
            task.items.append(TaskItem(product_id=pid, platform=platform, status="pending"))
    db.add(task)
    await db.commit()

    result = await db.execute(
        select(Task).options(selectinload(Task.items)).where(Task.id == task.id)
    )
    task = result.scalars().first()

    if body.schedule_type == "immediate":
        from jvlang.services.task_executor import execute_task_background
        execute_task_background(task.id)
    elif body.schedule_type == "once" and body.scheduled_at:
        from jvlang.services.scheduler_service import schedule_once
        schedule_once(task.id, body.scheduled_at)
    elif body.schedule_type == "cron" and body.cron_expr:
        from jvlang.services.scheduler_service import schedule_cron
        schedule_cron(task.id, body.cron_expr)

    return task


@router.put("/{task_id}/cancel")
async def cancel_task(task_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    task = await db.get(Task, task_id)
    if not task or task.user_id != user.id:
        raise HTTPException(404, "任务不存在")
    if task.status in ("done", "failed"):
        raise HTTPException(400, "任务已结束，无法取消")

    task.status = "cancelled"
    await db.commit()

    from jvlang.services.scheduler_service import remove_job
    remove_job(task_id)

    return {"message": "已取消"}
