"""Agent RPC: content_monitor.

Currently supports Xiaohongshu note metrics by scraping both the merchant Ark
note list and the creator-center note manager, then returning a merged content
metric list for the cloud service to persist.
"""
from __future__ import annotations

import hashlib
import logging
import re
from typing import Any

logger = logging.getLogger("agent.rpc_content_monitor")

XHS_PLATFORMS = {"xhs", "xhs_note", "xiaohongshu"}
DOUDIAN_PLATFORMS = {"doudian", "douyin"}
SUPPORTED_PLATFORMS = XHS_PLATFORMS | DOUDIAN_PLATFORMS


def _safe_name(value: str | None) -> str:
    if not value:
        return "default"
    return re.sub(r"[^a-zA-Z0-9_.-]+", "_", value).strip("_") or "default"


def _to_int(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, int):
        return value
    text = str(value).strip().replace(",", "")
    if not text or text in {"-", "--"}:
        return 0
    text = re.sub(r"\s+", "", text)
    try:
        if text[-1:] in {"w", "W", "万"}:
            return int(float(text[:-1]) * 10000)
        return int(float(text))
    except (ValueError, IndexError):
        match = re.search(r"([0-9]+(?:\.[0-9]+)?)([wW万]?)", text)
        if not match:
            return 0
        number = float(match.group(1))
        if match.group(2) in {"w", "W", "万"}:
            number *= 10000
        return int(number)


def _normalize_title(value: str | None) -> str:
    return re.sub(r"\s+", "", (value or "").strip()).lower()


def _normalize_published_at(value: str | None) -> str:
    text = (value or "").strip()
    text = re.sub(r"^发布时间[:：]?\s*", "", text)
    text = text.replace("/", "-")
    return re.sub(r"\s+", " ", text)


def _note_key(title: str | None, published_at: str | None) -> str:
    raw = f"{_normalize_title(title)}|{_normalize_published_at(published_at)}"
    return hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()


def _creator_profile_name(account_name: str | None) -> str:
    return f"xhs_note_{_safe_name(account_name)}"


def _merge_notes(ark_notes: list[dict[str, Any]], creator_notes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}

    for note in ark_notes:
        title = note.get("title") or ""
        published_at = _normalize_published_at(note.get("published_at") or note.get("published_at_text"))
        if not title:
            continue
        key = _note_key(title, published_at)
        row = rows.setdefault(
            key,
            {
                "platform_content_id": "",
                "content_id": "",
                "title": title,
                "note_title": title,
                "published_at": published_at,
                "views": 0,
                "ark_views": 0,
                "creator_views": 0,
                "likes": 0,
                "comments": 0,
                "collects": 0,
                "shares": 0,
                "status": "",
                "pay_gmv": 0,
                "pay_order_count": 0,
            },
        )
        ark_views = _to_int(note.get("views") if note.get("views") is not None else note.get("views_text"))
        row["title"] = title or row["title"]
        row["note_title"] = title or row["note_title"]
        row["published_at"] = published_at or row["published_at"]
        row["ark_views"] = ark_views
        row["views"] = row.get("creator_views") or ark_views
        row["status"] = note.get("status") or row.get("status") or ""
        row["pay_gmv"] = _to_int(note.get("pay_gmv") or note.get("pay_gmv_text"))
        row["pay_order_count"] = _to_int(note.get("pay_order_count") or note.get("pay_order_count_text"))

    for note in creator_notes:
        title = note.get("title") or ""
        published_at = _normalize_published_at(note.get("published_at") or note.get("published_at_text"))
        if not title:
            continue
        key = _note_key(title, published_at)
        row = rows.setdefault(
            key,
            {
                "platform_content_id": "",
                "content_id": "",
                "title": title,
                "note_title": title,
                "published_at": published_at,
                "views": 0,
                "ark_views": 0,
                "creator_views": 0,
                "likes": 0,
                "comments": 0,
                "collects": 0,
                "shares": 0,
                "status": "",
                "pay_gmv": 0,
                "pay_order_count": 0,
            },
        )
        creator_views = _to_int(note.get("views"))
        row["title"] = title or row["title"]
        row["note_title"] = title or row["note_title"]
        row["published_at"] = published_at or row["published_at"]
        row["creator_views"] = creator_views
        row["views"] = creator_views or row.get("ark_views") or 0
        row["likes"] = _to_int(note.get("likes"))
        row["comments"] = _to_int(note.get("comments"))
        row["collects"] = _to_int(note.get("collects"))
        row["shares"] = _to_int(note.get("shares"))

    return list(rows.values())


def _normalize_doudian_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for item in items:
        title = item.get("title") or item.get("note_title") or ""
        content_id = item.get("platform_content_id") or item.get("content_id") or ""
        if not title and not content_id:
            continue
        rows.append(
            {
                "platform_content_id": str(content_id or ""),
                "content_id": str(content_id or ""),
                "title": title,
                "note_title": title,
                "published_at": _normalize_published_at(item.get("published_at") or item.get("published_at_text")),
                "views": _to_int(item.get("views")),
                "likes": _to_int(item.get("likes")),
                "comments": _to_int(item.get("comments")),
                "collects": _to_int(item.get("collects")),
                "shares": _to_int(item.get("shares")),
                "status": item.get("status") or "",
                "pay_gmv": _to_int(item.get("pay_gmv") or item.get("direct_payment") or item.get("traffic_payment")),
                "pay_order_count": _to_int(item.get("pay_order_count")),
            }
        )
    return rows


async def _scrape_ark(params: dict) -> dict:
    try:
        from agent_scripts.xhs_note_monitor import scrape_notes
    except ImportError:
        from jvlang.agent_scripts.xhs_note_monitor import scrape_notes

    return await scrape_notes(
        params.get("account_name") or None,
        int(params.get("limit") or 50),
        int(params.get("max_scrolls") or 20),
        int(params.get("timeout") or 120),
        bool(params.get("keep_open", False)),
    )


async def _scrape_creator(params: dict) -> dict:
    try:
        from crawler.scrape_xhs_creator_notes import scrape_notes
    except ImportError:
        from jvlang.crawler.scrape_xhs_creator_notes import scrape_notes

    profile_name = params.get("creator_profile") or _creator_profile_name(params.get("account_name") or None)
    return await scrape_notes(
        profile_name,
        False,
        int(params.get("scrolls") or 3),
        params.get("profile_mode") or "cdp",
    )


async def _scrape_doudian(params: dict) -> dict:
    try:
        from agent_scripts.doudian_image_text_monitor import scrape_doudian_image_text
    except ImportError:
        from jvlang.agent_scripts.doudian_image_text_monitor import scrape_doudian_image_text

    state_file = params.get("state_file") or None
    if not state_file and params.get("account_name"):
        try:
            import config
        except ImportError:
            from jvlang import config

        state_file = config.get_state_file("doudian", params.get("account_name"))

    return await scrape_doudian_image_text(
        state_file=state_file,
        limit=int(params.get("limit") or 50),
        keep_open=bool(params.get("keep_open", False)),
        output_dir=params.get("output_dir") or None,
    )


async def rpc_content_monitor(params: dict) -> dict:
    platform = (params.get("platform") or "").strip().lower()
    if platform not in SUPPORTED_PLATFORMS:
        return {"ok": False, "unsupported": True, "error": f"{platform} content monitor is not implemented"}

    if platform in DOUDIAN_PLATFORMS:
        try:
            result = await _scrape_doudian(params)
            items = result.get("items", []) if isinstance(result, dict) else []
            contents = _normalize_doudian_items(items or [])
            return {
                "ok": bool(result.get("ok")) if isinstance(result, dict) else bool(contents),
                "platform": "doudian",
                "source": "management",
                "contents": contents,
                "sources": {"management": result},
                "errors": [] if isinstance(result, dict) and result.get("ok") else [{"source": "management", "error": str((result or {}).get("error") or "doudian scrape failed")[:500]}],
                "count": len(contents),
            }
        except Exception as exc:
            logger.exception("[content_monitor] doudian scrape failed")
            return {
                "ok": False,
                "platform": "doudian",
                "source": "management",
                "contents": [],
                "sources": {"management": {"ok": False, "error": str(exc)[:500], "items": []}},
                "errors": [{"source": "management", "error": str(exc)[:500]}],
                "count": 0,
            }

    source = (params.get("source") or "all").strip().lower()
    if source not in {"ark", "creator", "all"}:
        return {"ok": False, "error": f"unsupported xhs note monitor source: {source}"}

    results: dict[str, dict] = {}
    errors: list[dict[str, str]] = []
    ark_notes: list[dict[str, Any]] = []
    creator_notes: list[dict[str, Any]] = []

    if source in {"ark", "all"}:
        try:
            result = await _scrape_ark(params)
            results["ark"] = result
            if result.get("ok"):
                ark_notes = result.get("notes", []) or []
            else:
                errors.append({"source": "ark", "error": str(result.get("error") or "ark scrape failed")[:500]})
        except Exception as exc:
            logger.exception("[content_monitor] xhs ark scrape failed")
            errors.append({"source": "ark", "error": str(exc)[:500]})
            results["ark"] = {"ok": False, "error": str(exc)[:500], "notes": []}

    if source in {"creator", "all"}:
        try:
            result = await _scrape_creator(params)
            results["creator"] = result
            if result.get("ok"):
                creator_notes = result.get("notes", []) or []
            else:
                errors.append({"source": "creator", "error": str(result.get("error") or "creator scrape failed")[:500]})
        except Exception as exc:
            logger.exception("[content_monitor] xhs creator scrape failed")
            errors.append({"source": "creator", "error": str(exc)[:500]})
            results["creator"] = {"ok": False, "error": str(exc)[:500], "notes": []}

    contents = _merge_notes(ark_notes, creator_notes)
    ok = bool(contents) or not errors
    return {
        "ok": ok,
        "platform": "xhs",
        "source": source,
        "contents": contents,
        "sources": results,
        "errors": errors,
        "count": len(contents),
    }
