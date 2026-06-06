"""Xiaohongshu note monitor API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from jvlang.database import get_db
from jvlang.models import User
from jvlang.routers.auth import get_current_user
from jvlang.services.capability_service import require_feature, require_platform
from jvlang.services.xhs_note_monitor_service import list_xhs_note_metrics, trigger_xhs_note_monitor

router = APIRouter(dependencies=[Depends(get_current_user)])


class XhsNoteScrapeBody(BaseModel):
    browser_mode: str = "foreground"
    limit: int = Field(default=50, ge=1, le=200)
    max_scrolls: int = Field(default=20, ge=0, le=80)
    timeout: int = Field(default=120, ge=10, le=300)
    scrolls: int = Field(default=3, ge=0, le=20)


@router.get("/metrics")
async def metrics(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    matched_only: bool = Query(False),
):
    return await list_xhs_note_metrics(
        db,
        user_id=user.id,
        limit=limit,
        offset=offset,
        matched_only=matched_only,
    )


async def _scrape(
    source: str,
    body: XhsNoteScrapeBody,
    db: AsyncSession,
    user: User,
):
    await require_feature(db, user, "content_monitor")
    await require_platform(db, user, "xhs", "content_monitor")
    result = await trigger_xhs_note_monitor(
        db,
        user_id=user.id,
        source=source,
        browser_mode="hidden" if body.browser_mode == "hidden" else "foreground",
        limit=body.limit,
        max_scrolls=body.max_scrolls,
        timeout=body.timeout,
        scrolls=body.scrolls,
    )
    return {"ok": result.get("ok", False), "platform": "xhs", "source": source, "result": result}


@router.post("/scrape/ark")
async def scrape_ark(
    body: XhsNoteScrapeBody = XhsNoteScrapeBody(),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await _scrape("ark", body, db, user)


@router.post("/scrape/creator")
async def scrape_creator(
    body: XhsNoteScrapeBody = XhsNoteScrapeBody(),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await _scrape("creator", body, db, user)


@router.post("/scrape/all")
async def scrape_all(
    body: XhsNoteScrapeBody = XhsNoteScrapeBody(),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await _scrape("all", body, db, user)
