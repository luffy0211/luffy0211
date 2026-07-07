"""XHS note matching contract.

XHS note monitor pages currently expose title + shop context, but no stable
note id. Keep the matching rules explicit and shared by publish and monitor
code so we do not silently drift back to global title matching.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

XHS_TITLE_LIMIT = 20
XHS_CONTENT_CODES = ("xhs", "xhs_note", "xiaohongshu")
ACTIVE_TITLE_STATUSES = ("pending", "scheduled", "review", "published")


def actual_xhs_title(value: str | None) -> str:
    """Return the exact title sent to XHS under the current publisher limit."""
    return (value or "").strip()[:XHS_TITLE_LIMIT]


def normalize_title_match_key(value: str | None) -> str:
    """Build a conservative title match key.

    We only normalize shape differences that XHS/backend display can introduce.
    No fuzzy, contains, or similarity matching is allowed because there is no
    stable note id to disambiguate bad matches.
    """
    text = unicodedata.normalize("NFKC", (value or "").strip()).lower()
    return re.sub(r"\s+", "", text)


def xhs_title_match_key(value: str | None, *, already_actual: bool = False) -> str:
    title = value if already_actual else actual_xhs_title(value)
    return normalize_title_match_key(title)


def content_title_match_key(content) -> str:
    return (
        (getattr(content, "title_match_key", "") or "").strip()
        or xhs_title_match_key(getattr(content, "published_title", "") or getattr(content, "title", ""))
    )


def metric_title_match_key(metric) -> str:
    return (
        (getattr(metric, "title_match_key", "") or "").strip()
        or normalize_title_match_key(getattr(metric, "title", ""))
    )


async def find_duplicate_xhs_titles(
    db: AsyncSession,
    *,
    user_id: int,
    shop_account_id: int,
    title_match_key: str,
    exclude_content_id: int | None = None,
    statuses: Iterable[str] = ACTIVE_TITLE_STATUSES,
) -> list:
    """Find active XHS contents with the same shop + title match key."""
    if not title_match_key:
        return []

    from jvlang.models import ImageTextContent, Product

    rows = (
        await db.execute(
            select(ImageTextContent)
            .join(Product, ImageTextContent.product_id == Product.id)
            .where(
                Product.user_id == user_id,
                ImageTextContent.shop_account_id == shop_account_id,
                ImageTextContent.platform.in_(XHS_CONTENT_CODES),
                ImageTextContent.status.in_(tuple(statuses)),
            )
        )
    ).scalars().all()
    duplicates = []
    for content in rows:
        if exclude_content_id and content.id == exclude_content_id:
            continue
        if content_title_match_key(content) == title_match_key:
            duplicates.append(content)
    return duplicates


async def ensure_unique_xhs_title(
    db: AsyncSession,
    *,
    user_id: int,
    shop_account_id: int,
    title: str,
    exclude_content_id: int | None = None,
) -> tuple[str, str]:
    """Validate the shop-scoped XHS title contract.

    Returns ``(published_title, title_match_key)`` for callers to persist.
    """
    published_title = actual_xhs_title(title)
    title_match_key = xhs_title_match_key(published_title, already_actual=True)
    if not title_match_key:
        raise ValueError("小红书标题不能为空")

    duplicates = await find_duplicate_xhs_titles(
        db,
        user_id=user_id,
        shop_account_id=shop_account_id,
        title_match_key=title_match_key,
        exclude_content_id=exclude_content_id,
    )
    if duplicates:
        raise ValueError("同一小红书店铺下已存在相同标题，请重新生成或修改标题")
    return published_title, title_match_key
