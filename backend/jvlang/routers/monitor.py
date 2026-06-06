"""监控 API — 风控自检 + 日度闭环触发"""
from fastapi import APIRouter, Depends, Response
from fastapi import Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from jvlang.database import get_db
from jvlang.models import User
from jvlang.routers.auth import get_current_user
from jvlang.services.capability_service import require_feature

router = APIRouter(dependencies=[Depends(get_current_user)])


class DailyBatchRequest(BaseModel):
    browser_mode: str = "foreground"


@router.get("/risk-audit")
async def get_risk_audit(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await require_feature(db, user, "risk_monitor")
    from jvlang.services.risk_monitor import run_full_risk_audit
    return await run_full_risk_audit()


@router.post("/daily-batch")
async def run_daily_batch(
    body: DailyBatchRequest = DailyBatchRequest(),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await require_feature(db, user, "risk_monitor")
    from jvlang.services.sales_monitor import take_all_snapshots, check_delist_candidates
    from jvlang.services.hot_product_service import scan_and_trigger
    from jvlang.services.delist_service import batch_delist, archive_old_delisted
    from jvlang.services.dispatch_fallback import run_daily_fallback_check

    browser_mode = "hidden" if body.browser_mode == "hidden" else "foreground"
    snapshots = await take_all_snapshots(db, browser_mode=browser_mode, user_id=user.id)
    hot_result = await scan_and_trigger(db, user_id=user.id)
    delist_candidates = await check_delist_candidates(db, user_id=user.id)

    stats_map = {d["product_id"]: d for d in delist_candidates}
    delist_result = await batch_delist(db, [d["product_id"] for d in delist_candidates], stats_map)
    archived = await archive_old_delisted(db)
    fallback = await run_daily_fallback_check(db)

    return {
        "snapshots": snapshots,
        "hot_triggered": hot_result["triggered"],
        "delisted": delist_result["success"],
        "archived": archived,
        "fallback": fallback["fallback_count"],
    }


@router.get("/hot-products")
async def get_hot_products(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    from jvlang.services.sales_monitor import check_hot_products
    return await check_hot_products(db, user_id=user.id)


@router.get("/delist-candidates")
async def get_delist_candidates(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    from jvlang.services.sales_monitor import check_delist_candidates
    return await check_delist_candidates(db, user_id=user.id)


@router.get("/monitored-products")
async def get_monitored_products(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    from jvlang.services.sales_monitor import get_monitored_products as _get
    return await _get(db, user_id=user.id)


@router.get("/failures/summary")
async def get_failure_summary(
    days: int = Query(1, ge=1, le=30),
    status: str = Query(""),
    platform: str = Query(""),
    failure_category: str = Query(""),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    from jvlang.services.failure_ledger import summarize_failures

    return await summarize_failures(
        db,
        user_id=user.id,
        days=days,
        status=status.strip(),
        platform=platform.strip(),
        failure_category=failure_category.strip(),
    )


@router.get("/failures/export")
async def export_failure_ledger(
    days: int = Query(1, ge=1, le=30),
    status: str = Query(""),
    platform: str = Query(""),
    failure_category: str = Query(""),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    from jvlang.services.failure_ledger import export_failures_csv

    csv_text = await export_failures_csv(
        db,
        user_id=user.id,
        days=days,
        status=status.strip(),
        platform=platform.strip(),
        failure_category=failure_category.strip(),
    )
    filename = f"failure_ledger_{days}d.csv"
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/failures")
async def get_failures(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    days: int | None = Query(None, ge=1, le=30),
    status: str = Query(""),
    platform: str = Query(""),
    failure_category: str = Query(""),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    from jvlang.services.failure_ledger import list_failures

    return await list_failures(
        db,
        user_id=user.id,
        page=page,
        page_size=page_size,
        days=days,
        status=status.strip(),
        platform=platform.strip(),
        failure_category=failure_category.strip(),
    )


@router.delete("/monitored-products/{product_id}")
async def delete_monitored_product(product_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await require_feature(db, user, "risk_monitor")
    from jvlang.services.sales_monitor import remove_from_monitoring
    ok = await remove_from_monitoring(db, product_id, user_id=user.id)
    return {"ok": ok}
