"""Scrape Qianniu content-center work metrics.

The list page contains basic work rows. Per-work heat metrics live behind the
row action "数据", which opens a contentDetail page with tab=2.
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

LIST_URL = "https://myseller.taobao.com/home.htm/content-center/list?tab=guanghe"
DETAIL_URL = (
    "https://myseller.taobao.com/home.htm/guanghe-creator/contentDetail"
    "?contentId={content_id}&tab=2&mode=0&contentType=article&source=qn_pc"
)


def _default_state_file() -> str:
    try:
        import config

        return config.QIANNIU_STATE_FILE
    except Exception:
        return str(Path(JVLANG_DIR) / "state" / "qianniu_state.json")


def _default_output_dir() -> Path:
    return Path(JVLANG_DIR) / "data" / "qianniu_content_monitor"


def _clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _to_number(value: str) -> int:
    text = _clean(value).replace(",", "")
    if not text or text in {"-", "--"}:
        return 0
    m = re.search(r"-?\d+(?:\.\d+)?", text)
    if not m:
        return 0
    number = float(m.group(0))
    if "万" in text:
        number *= 10000
    return int(number)


async def _scrape_list(page: Page, limit: int) -> list[dict[str, Any]]:
    rows = await page.evaluate(
        """(limit) => {
            const clean = (v) => String(v || '').replace(/\\s+/g, ' ').trim();
            const rows = Array.from(document.querySelectorAll('tr.next-table-row, tr[role=row]'))
                .filter((tr) => clean(tr.innerText).includes('ID:'));
            return rows.slice(0, limit || rows.length).map((tr) => {
                const cells = Array.from(tr.children).map((td) => clean(td.innerText));
                const title = clean(tr.querySelector('[class*=ContentTitle_title]')?.innerText || '');
                const cover = tr.querySelector('img')?.src || '';
                return { cells, title, cover };
            });
        }""",
        limit,
    )
    works: list[dict[str, Any]] = []
    for row in rows:
        cells = row.get("cells") or []
        info = cells[0] if cells else ""
        id_match = re.search(r"ID:(\d+)", info)
        time_match = re.search(r"(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})", info)
        image_count_match = re.match(r"^(\d+)\s+", info)
        works.append(
            {
                "title": row.get("title") or re.sub(r"ID:.*$", "", info).strip(),
                "platform_content_id": id_match.group(1) if id_match else "",
                "published_at": time_match.group(1) if time_match else "",
                "image_count": int(image_count_match.group(1)) if image_count_match else 0,
                "review_status": cells[1] if len(cells) > 1 else "",
                "topic_info": cells[2] if len(cells) > 2 else "",
                "actions": cells[3] if len(cells) > 3 else "",
                "cover": row.get("cover") or "",
                "raw_cells": cells,
            }
        )
    return [work for work in works if work.get("platform_content_id")]


async def _scrape_detail(page: Page, content_id: str) -> dict[str, Any]:
    await page.goto(DETAIL_URL.format(content_id=content_id), wait_until="domcontentloaded", timeout=60000)
    await page.wait_for_timeout(5000)
    lines = await page.evaluate(
        """() => (document.body.innerText || '')
            .split(String.fromCharCode(10))
            .map((s) => s.trim())
            .filter(Boolean)"""
    )
    body_text = " ".join(lines)

    def value_after(label: str) -> str:
        for i, line in enumerate(lines):
            if line == label:
                for candidate in lines[i + 1 : i + 5]:
                    if candidate.startswith("较") or candidate in {"-", "--"}:
                        if candidate in {"-", "--"}:
                            return candidate
                        continue
                    return candidate
        m = re.search(re.escape(label) + r"\s+([-\d,.万秒分:]+)", body_text)
        return m.group(1) if m else ""

    return {
        "views": _to_number(value_after("内容查看次数")),
        "avg_stay": _clean(value_after("次均停留时长")),
        "interactions": _to_number(value_after("互动次数")),
        "likes": _to_number(value_after("点赞次数")),
        "comments": _to_number(value_after("评论次数")),
        "shares": _to_number(value_after("分享次数")),
        "detail_text": body_text[:2000],
    }


async def scrape_qianniu_content(
    state_file: str | None = None,
    limit: int = 20,
    keep_open: bool = False,
    output_dir: str | None = None,
) -> dict[str, Any]:
    state = state_file or _default_state_file()
    if state and not os.path.exists(state):
        raise FileNotFoundError(f"Qianniu state file not found: {state}")

    async with async_playwright() as p:
        browser = await launch_browser(p, channel="msedge", foreground=True)
        ctx = await create_context(browser, state_file=state, no_viewport=True)
        page = await ctx.new_page()
        await page.goto(LIST_URL, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(8000)
        await page.wait_for_function(
            """() => Array.from(document.querySelectorAll('tr.next-table-row, tr[role=row]'))
                .some((tr) => (tr.innerText || '').includes('ID:'))""",
            timeout=20000,
        )

        works = await _scrape_list(page, limit)
        detail_page = await ctx.new_page()
        for work in works:
            metrics = await _scrape_detail(detail_page, work["platform_content_id"])
            work.update(metrics)

        out_dir = Path(output_dir) if output_dir else _default_output_dir()
        out_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        screenshot = out_dir / f"qianniu_content_monitor_{ts}.png"
        output = out_dir / f"qianniu_content_monitor_{ts}.json"
        await page.screenshot(path=str(screenshot), full_page=True)
        result = {
            "ok": True,
            "platform": "qianniu",
            "scraped_at": datetime.now().isoformat(timespec="seconds"),
            "url": LIST_URL,
            "count": len(works),
            "items": works,
            "screenshot": str(screenshot),
            "output": str(output),
        }
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        if not keep_open:
            await browser.close()
        return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Scrape Qianniu content-center heat metrics.")
    parser.add_argument("--state-file", default=None)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--keep-open", action="store_true")
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args()
    result = asyncio.run(
        scrape_qianniu_content(
            state_file=args.state_file,
            limit=args.limit,
            keep_open=args.keep_open,
            output_dir=args.output_dir,
        )
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
