"""Scrape Doudian image-text management metrics.

Opens the Doudian image-text operation page, switches to the management table,
and extracts visible image-text rows such as title, content id, publish time,
status, views, GPM, payment amounts, and interaction metrics.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

JVLANG_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.dirname(JVLANG_DIR)
sys.path.insert(0, JVLANG_DIR)
sys.path.insert(0, BACKEND_DIR)

from playwright.async_api import Page, async_playwright

from utils.browser import create_context, launch_browser

CONTENT_URL = "https://fxg.jinritemai.com/ffa/content-tool/image-text-operation"


def _default_state_file() -> str:
    try:
        import config

        return config.DOUDIAN_STATE_FILE
    except Exception:
        return str(Path(JVLANG_DIR) / "state" / "doudian_state.json")


def _default_output_dir() -> Path:
    return Path(JVLANG_DIR) / "data" / "doudian_image_text_monitor"


def _clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _to_int(value: str) -> int:
    text = _clean_text(value).replace(",", "")
    if not text or text in {"-", "--"}:
        return 0
    m = re.search(r"-?\d+(?:\.\d+)?", text)
    if not m:
        return 0
    number = float(m.group(0))
    if "万" in text:
        number *= 10000
    return int(number)


def _money(value: str) -> float:
    text = _clean_text(value).replace(",", "").replace("¥", "")
    m = re.search(r"-?\d+(?:\.\d+)?", text)
    return float(m.group(0)) if m else 0.0


def _parse_first_cell(text: str, title: str, cover_info: list[str], publish_info: list[str], id_info: list[str]) -> dict[str, Any]:
    raw = _clean_text(text)
    note_id = ""
    published_at = ""
    image_count = 0
    publish_method = ""

    id_text = " ".join(id_info) or raw
    id_match = re.search(r"\b(\d{12,})\b", id_text)
    if id_match:
        note_id = id_match.group(1)

    cover_text = " ".join(cover_info) or raw
    time_match = re.search(r"(\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2})\s*发布", cover_text)
    if time_match:
        published_at = time_match.group(1)

    count_match = re.search(r"(\d+)\s*张", cover_text)
    if count_match:
        image_count = int(count_match.group(1))

    method_text = " ".join(publish_info)
    method_match = re.search(r"(手动发布|自动发布|定时发布)", method_text)
    if method_match:
        publish_method = method_match.group(1)

    return {
        "title": _clean_text(title),
        "platform_content_id": note_id,
        "published_at": published_at,
        "image_count": image_count,
        "publish_method": publish_method,
        "raw_info": raw,
    }


def _parse_interactions(text: str) -> dict[str, int]:
    result = {"likes": 0, "comments": 0, "follows": 0}
    for label, key in [("点赞", "likes"), ("评论", "comments"), ("关注", "follows")]:
        m = re.search(label + r"\s*([-\d,.万]+)", text)
        if m:
            result[key] = _to_int(m.group(1))
    return result


async def _click_image_text_management(page: Page) -> None:
    # The page often opens on management when activeTab=management is present.
    # Still click the visible tab when it exists so the scraper works from the
    # default operation page as well.
    for sel in [
        'text=图文管理',
        'button:has-text("图文管理")',
        '[role="tab"]:has-text("图文管理")',
    ]:
        try:
            loc = page.locator(sel).first
            await loc.wait_for(state="visible", timeout=3000)
            await loc.click()
            await page.wait_for_timeout(1500)
            return
        except Exception:
            continue


async def _scrape_table(page: Page, limit: int) -> list[dict[str, Any]]:
    rows = await page.evaluate(
        """(limit) => {
            const clean = (v) => String(v || '').replace(/\\s+/g, ' ').trim();
            const rows = Array.from(document.querySelectorAll('tbody tr'))
                .filter((tr) => clean(tr.innerText));
            return rows.slice(0, limit || rows.length).map((tr) => {
                const cells = Array.from(tr.children).map((td) => clean(td.innerText));
                const qs = (sel) => clean(tr.querySelector(sel)?.innerText || '');
                const qsa = (sel) => Array.from(tr.querySelectorAll(sel))
                    .map((el) => clean(el.innerText || el.textContent || ''))
                    .filter(Boolean);
                return {
                    cells,
                    title: qs('[class*=title]'),
                    cover_info: qsa('[class*=coverInfo]'),
                    publish_info: qsa('[class*=publishInfo]'),
                    id_info: qsa('[class*=idInfo]'),
                };
            });
        }""",
        limit,
    )

    items: list[dict[str, Any]] = []
    for row in rows:
        cells = row.get("cells") or []
        if len(cells) < 10:
            continue
        first = _parse_first_cell(
            cells[0],
            row.get("title") or cells[0],
            row.get("cover_info") or [],
            row.get("publish_info") or [],
            row.get("id_info") or [],
        )
        interactions = _parse_interactions(cells[9])
        items.append(
            {
                **first,
                "product_info": cells[1],
                "work_display": cells[2],
                "status": cells[3],
                "search_config_status": cells[4],
                "views": _to_int(cells[5]),
                "gpm": _money(cells[6]),
                "direct_payment": _money(cells[7]),
                "traffic_payment": _money(cells[8]),
                **interactions,
                "raw_cells": cells,
            }
        )
    return items


async def scrape_doudian_image_text(
    state_file: str | None = None,
    limit: int = 20,
    keep_open: bool = False,
    output_dir: str | None = None,
) -> dict[str, Any]:
    state = state_file or _default_state_file()
    if state and not os.path.exists(state):
        raise FileNotFoundError(f"Doudian state file not found: {state}")

    async with async_playwright() as p:
        browser = await launch_browser(p, channel="msedge", foreground=True)
        ctx = await create_context(browser, state_file=state, no_viewport=True)
        page = await ctx.new_page()
        await page.goto(CONTENT_URL, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(2500)
        await _click_image_text_management(page)
        await page.wait_for_function(
            """() => Array.from(document.querySelectorAll('tbody tr'))
                .some((tr) => (tr.innerText || '').replace(/\\s+/g, ' ').trim())""",
            timeout=15000,
        )
        await page.wait_for_timeout(1000)

        notes = await _scrape_table(page, limit)

        out_dir = Path(output_dir) if output_dir else _default_output_dir()
        out_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        screenshot = out_dir / f"doudian_image_text_monitor_{ts}.png"
        output = out_dir / f"doudian_image_text_monitor_{ts}.json"
        await page.screenshot(path=str(screenshot), full_page=True)

        result = {
            "ok": True,
            "platform": "doudian",
            "scraped_at": datetime.now().isoformat(timespec="seconds"),
            "url": page.url,
            "count": len(notes),
            "items": notes,
            "screenshot": str(screenshot),
            "output": str(output),
        }
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

        if not keep_open:
            await browser.close()
        return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Scrape Doudian image-text management metrics.")
    parser.add_argument("--state-file", default=None)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--keep-open", action="store_true")
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args()

    result = asyncio.run(
        scrape_doudian_image_text(
            state_file=args.state_file,
            limit=args.limit,
            keep_open=args.keep_open,
            output_dir=args.output_dir,
        )
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
