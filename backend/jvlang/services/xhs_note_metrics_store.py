"""Persist Xiaohongshu note monitor results into one merged table."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from typing import Any

from sqlalchemy import select

from jvlang.services.xhs_note_contract import normalize_title_match_key


def _to_int(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, int):
        return value
    text = str(value).strip().replace(",", "")
    if not text or text in {"-", "--"}:
        return 0
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)([wW万]?)", text)
    if not match:
        return 0
    number = float(match.group(1))
    if match.group(2) in {"w", "W", "万"}:
        number *= 10000
    return int(number)


def _normalize_title(value: str | None) -> str:
    return normalize_title_match_key(value)


def _normalize_published_at(value: str | None) -> str:
    text = (value or "").strip()
    text = re.sub(r"^发布时间[:：]\s*", "", text)
    text = text.replace("/", "-")
    return re.sub(r"\s+", " ", text)


def make_note_key(
    title: str | None,
    published_at: str | None,
    *,
    user_id: int | None = None,
    shop_account_id: int | None = None,
    account_name: str = "",
) -> str:
    scope = ""
    if user_id is not None or shop_account_id is not None or account_name:
        scope = f"{user_id or ''}|{shop_account_id or ''}|{(account_name or '').strip()}"
    title_key = _normalize_title(title)
    published_key = _normalize_published_at(published_at)
    raw = f"{title_key}|{published_key}" if not scope else f"{scope}|{title_key}|{published_key}"
    return hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()


def _merge_metric_row(target, source) -> None:
    """Move legacy unscoped values onto the scoped row before deleting it."""
    numeric_fields = [
        "ark_views",
        "creator_views",
        "likes",
        "comments",
        "collects",
        "shares",
        "pay_gmv",
        "pay_order_count",
    ]
    text_fields = [
        "title",
        "title_match_key",
        "published_at",
        "status",
        "ark_raw_json",
        "creator_raw_json",
        "match_status",
        "match_method",
        "match_reason",
    ]
    nullable_fields = [
        "user_id",
        "shop_account_id",
        "matched_content_id",
        "matched_product_id",
        "matched_at",
        "scraped_at",
        "created_at",
        "updated_at",
    ]
    for field in numeric_fields:
        if not getattr(target, field, 0) and getattr(source, field, 0):
            setattr(target, field, getattr(source, field))
    for field in text_fields:
        if not (getattr(target, field, "") or "").strip() and (getattr(source, field, "") or "").strip():
            setattr(target, field, getattr(source, field))
    for field in nullable_fields:
        if getattr(target, field, None) is None and getattr(source, field, None) is not None:
            setattr(target, field, getattr(source, field))


def normalize_ark_note(note: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": note.get("title") or "",
        "published_at": _normalize_published_at(note.get("published_at") or note.get("published_at_text")),
        "ark_views": _to_int(note.get("views") if note.get("views") is not None else note.get("views_text")),
        "status": note.get("status") or "",
        "pay_gmv": _to_int(note.get("pay_gmv")),
        "pay_order_count": _to_int(note.get("pay_order_count")),
        "ark_raw_json": json.dumps(note, ensure_ascii=False),
    }


def normalize_creator_note(note: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": note.get("title") or "",
        "published_at": _normalize_published_at(note.get("published_at") or note.get("published_at_text")),
        "creator_views": _to_int(note.get("views")),
        "likes": _to_int(note.get("likes")),
        "comments": _to_int(note.get("comments")),
        "collects": _to_int(note.get("collects")),
        "shares": _to_int(note.get("shares")),
        "creator_raw_json": json.dumps(note, ensure_ascii=False),
    }


async def ensure_xhs_note_metrics_table() -> None:
    from jvlang.database import Base, engine
    from jvlang.models import XhsNoteMetric  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def save_xhs_note_metrics(
    source: str,
    notes: list[dict[str, Any]],
    *,
    user_id: int | None = None,
    shop_account_id: int | None = None,
    account_name: str = "",
) -> dict[str, int]:
    """Upsert notes from one source into xhs_note_metrics.

    source: "ark" for 千帆商家后台, "creator" for 创作者中心.
    """
    source = source.strip().lower()
    if source not in {"ark", "creator"}:
        raise ValueError(f"unsupported xhs note metric source: {source}")

    await ensure_xhs_note_metrics_table()

    from jvlang.database import async_session
    from jvlang.models import XhsNoteMetric

    normalized = [
        normalize_ark_note(note) if source == "ark" else normalize_creator_note(note)
        for note in notes
        if (note.get("title") or "").strip()
    ]

    inserted = 0
    updated = 0
    now = datetime.now()
    async with async_session() as db:
        for item in normalized:
            title_match_key = normalize_title_match_key(item.get("title"))
            legacy_note_key = make_note_key(item.get("title"), item.get("published_at"))
            note_key = make_note_key(
                item.get("title"),
                item.get("published_at"),
                user_id=user_id,
                shop_account_id=shop_account_id,
                account_name=account_name,
            )
            existing = await db.execute(select(XhsNoteMetric).where(XhsNoteMetric.note_key == note_key))
            row = existing.scalars().first()
            legacy_row = None
            has_scope = user_id is not None or shop_account_id is not None or bool(account_name)
            if has_scope and legacy_note_key != note_key:
                legacy = await db.execute(select(XhsNoteMetric).where(XhsNoteMetric.note_key == legacy_note_key))
                legacy_row = legacy.scalars().first()
            if row is None:
                if legacy_row is not None:
                    row = legacy_row
                    row.note_key = note_key
                    updated += 1
                else:
                    row = XhsNoteMetric(
                        note_key=note_key,
                        user_id=user_id,
                        shop_account_id=shop_account_id,
                        account_name=account_name or "",
                        title=item.get("title") or "",
                        title_match_key=title_match_key,
                        published_at=item.get("published_at") or "",
                    )
                    db.add(row)
                    inserted += 1
            else:
                updated += 1
                if legacy_row is not None and legacy_row.id != row.id:
                    _merge_metric_row(row, legacy_row)
                    await db.delete(legacy_row)

            if user_id is not None:
                row.user_id = user_id
            if shop_account_id is not None:
                row.shop_account_id = shop_account_id
            if account_name:
                row.account_name = account_name
            row.title = item.get("title") or row.title
            row.title_match_key = title_match_key or row.title_match_key
            row.published_at = item.get("published_at") or row.published_at
            row.scraped_at = now
            row.updated_at = now
            if not row.match_status:
                row.match_status = "unmatched"

            if source == "ark":
                row.ark_views = _to_int(item.get("ark_views"))
                row.status = item.get("status") or row.status
                row.pay_gmv = _to_int(item.get("pay_gmv"))
                row.pay_order_count = _to_int(item.get("pay_order_count"))
                row.ark_raw_json = item.get("ark_raw_json") or "{}"
            else:
                row.creator_views = _to_int(item.get("creator_views"))
                row.likes = _to_int(item.get("likes"))
                row.comments = _to_int(item.get("comments"))
                row.collects = _to_int(item.get("collects"))
                row.shares = _to_int(item.get("shares"))
                row.creator_raw_json = item.get("creator_raw_json") or "{}"

        await db.commit()

    return {"total": len(normalized), "inserted": inserted, "updated": updated}
