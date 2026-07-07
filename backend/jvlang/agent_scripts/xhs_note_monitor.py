"""Standalone Xiaohongshu note-list monitor.

Uses the merchant-console Edge profile created by login/xiaohongshu_login.py,
opens https://ark.xiaohongshu.com/app-note/note-list, and extracts note title
plus noteBrowseNum30d from the visible/scroll-loaded table rows.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import socket
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

JVLANG_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.dirname(JVLANG_DIR)
sys.path.insert(0, JVLANG_DIR)
sys.path.insert(0, BACKEND_DIR)

NOTE_LIST_URL = "https://ark.xiaohongshu.com/app-note/note-list"
LOGIN_URL_MARKERS = ("login", "passport", "signin")
LOGIN_TEXT_MARKERS = ("短信登录", "账号登录", "扫码登录", "请输入手机号")

logger = logging.getLogger("xhs_note_monitor")


def _safe_name(value: str | None) -> str:
    if not value:
        return "default"
    return re.sub(r"[^a-zA-Z0-9_.-]+", "_", value).strip("_") or "default"


def _profile_dir(account_name: str | None) -> Path:
    local = os.environ.get("LOCALAPPDATA", os.path.expanduser("~\\AppData\\Local"))
    return Path(local) / "Jvlang" / "login-profiles" / f"xhs_{_safe_name(account_name)}"


def _project_dir() -> Path:
    return Path(__file__).resolve().parents[1]


def _default_output_dir() -> Path:
    return _project_dir() / "data" / "xhs_note_monitor"


def _pick_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _find_edge_exe() -> str:
    try:
        from utils.browser import _find_edge_exe as find_edge

        edge = find_edge()
        if edge:
            return edge
    except Exception:
        pass

    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
    ]
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return candidate
    raise RuntimeError("未找到 Microsoft Edge")


def _existing_debug_ports(profile_dir: Path) -> list[int]:
    if os.name != "nt":
        return []
    # Command lines may contain mixed slash styles or quoted paths. Match the
    # stable profile folder name instead of the full localized Windows path.
    needle = profile_dir.name
    command = (
        "$needle = '" + needle.replace("'", "''") + "'; "
        "Get-CimInstance Win32_Process -Filter \"name='msedge.exe'\" | "
        "Where-Object { $_.CommandLine -like \"*$needle*\" -and $_.CommandLine -like \"*remote-debugging-port*\" } | "
        "ForEach-Object { $_.CommandLine }"
    )
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=5,
        )
    except Exception:
        return []
    ports: list[int] = []
    for match in re.finditer(r"--remote-debugging-port=(\d+)", completed.stdout or ""):
        try:
            ports.append(int(match.group(1)))
        except ValueError:
            pass
    return list(dict.fromkeys(ports))


def _to_int(value: Any) -> int:
    if value is None:
        return 0
    text = str(value).strip().replace(",", "")
    if not text or text in {"-", "--"}:
        return 0
    text = re.sub(r"\s+", "", text)
    try:
        if text.endswith(("万", "w", "W")):
            return int(float(text[:-1]) * 10000)
        return int(float(text))
    except ValueError:
        match = re.search(r"([0-9][0-9,]*(?:\.\d+)?\s*[万wW]?)", text)
        return _to_int(match.group(1)) if match else 0


async def _connect_cdp(playwright, port: int):
    browser = await playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
    context = browser.contexts[0] if browser.contexts else await browser.new_context(
        locale="zh-CN",
        timezone_id="Asia/Shanghai",
        no_viewport=True,
    )
    return browser, context


async def _launch_visible_profile(playwright, profile_dir: Path):
    for port in _existing_debug_ports(profile_dir):
        try:
            browser, context = await _connect_cdp(playwright, port)
            logger.info("复用已打开的小红书 Edge profile，CDP 端口: %s", port)
            return browser, context, False
        except Exception as exc:
            logger.warning("复用已打开 Edge CDP 端口失败 %s: %s", port, exc)

    edge_exe = _find_edge_exe()
    port = _pick_port()
    profile_dir.mkdir(parents=True, exist_ok=True)
    args = [
        edge_exe,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "--start-maximized",
        "--disable-blink-features=AutomationControlled",
        "--disable-infobars",
        NOTE_LIST_URL,
    ]
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    last_error: Exception | None = None
    for _ in range(80):
        await asyncio.sleep(0.5)
        try:
            browser, context = await _connect_cdp(playwright, port)
            return browser, context, True
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"连接小红书登录 profile 的 Edge 超时: {last_error!r}")


async def _wait_note_list_ready(page, timeout_seconds: int) -> tuple[bool, str | None]:
    deadline = asyncio.get_running_loop().time() + timeout_seconds
    while asyncio.get_running_loop().time() < deadline:
        current_url = page.url.lower()
        body_text = ""
        title = ""
        try:
            title = await page.title()
            body_text = (await page.locator("body").inner_text(timeout=2000))[:3000]
        except Exception:
            pass

        if any(marker in current_url for marker in LOGIN_URL_MARKERS):
            return False, "当前跳到登录页，登录态失效或没有复用到登录 profile"
        if any(marker in body_text for marker in LOGIN_TEXT_MARKERS):
            return False, "页面显示登录组件，登录态失效"
        if "app-note/note-list" in current_url and (
            "笔记列表" in title
            or "笔记信息" in body_text
            or "笔记阅读数" in body_text
            or await page.locator('th[data-key="noteInfo"], th[data-key="noteBrowseNum30d"]').count() > 0
        ):
            return True, None
        await asyncio.sleep(1)
    return False, f"等待笔记列表加载超时，当前地址: {page.url}"


async def _extract_table_rows(page) -> list[dict[str, Any]]:
    rows = await page.evaluate(
        """() => {
            const clean = (value) => (value || '').replace(/\\s+/g, ' ').trim();
            const firstText = (root, selectors) => {
                for (const selector of selectors) {
                    const el = root.querySelector(selector);
                    const text = clean(el?.innerText || el?.textContent || el?.getAttribute?.('alt'));
                    if (text) return text;
                }
                return '';
            };
            const output = [];
            for (const table of document.querySelectorAll('table')) {
                const headers = Array.from(table.querySelectorAll('thead th')).map((th) => ({
                    key: th.getAttribute('data-key') || '',
                    text: clean(th.innerText || th.textContent),
                }));
                const noteIndex = headers.findIndex((h) => h.key === 'noteInfo' || h.text.includes('笔记信息'));
                const browseIndex = headers.findIndex((h) => h.key === 'noteBrowseNum30d' || h.text.includes('笔记阅读数'));
                const statusIndex = headers.findIndex((h) => h.key === 'noteStatus' || h.text.includes('发布状态'));
                const payGmvIndex = headers.findIndex((h) => h.key === 'notePayGmv' || h.text.includes('支付金额'));
                const orderIndex = headers.findIndex((h) => h.key === 'notePayOrderCnt' || h.text.includes('支付订单'));
                if (noteIndex < 0 || browseIndex < 0) continue;

                for (const row of table.querySelectorAll('tbody tr')) {
                    const cells = Array.from(row.querySelectorAll(':scope > td'));
                    const noteCell = cells[noteIndex];
                    const browseCell = cells[browseIndex];
                    if (!noteCell || !browseCell) continue;

                    const title = firstText(noteCell, [
                        '.note-card__content .d-text',
                        '.note-card__content span',
                        '.note-card img[alt]',
                        'img[alt]',
                        '.d-text'
                    ]);
                    if (!title) continue;
                    const publishedAtText = firstText(noteCell, ['.note-card__desc-row span', '[class*="desc-row"] span']);
                    const hrefs = Array.from(row.querySelectorAll('a[href]')).map((a) => a.href).filter(Boolean);
                    output.push({
                        title,
                        views_text: clean(browseCell.innerText || browseCell.textContent),
                        status: statusIndex >= 0 ? clean(cells[statusIndex]?.innerText || cells[statusIndex]?.textContent) : '',
                        pay_gmv_text: payGmvIndex >= 0 ? clean(cells[payGmvIndex]?.innerText || cells[payGmvIndex]?.textContent) : '',
                        pay_order_count_text: orderIndex >= 0 ? clean(cells[orderIndex]?.innerText || cells[orderIndex]?.textContent) : '',
                        published_at_text: publishedAtText,
                        hrefs,
                    });
                }
            }
            return output;
        }"""
    )
    normalized: list[dict[str, Any]] = []
    for row in rows:
        normalized.append(
            {
                "title": row.get("title", ""),
                "views": _to_int(row.get("views_text")),
                "views_text": row.get("views_text", ""),
                "status": row.get("status", ""),
                "pay_gmv": _to_int(row.get("pay_gmv_text")),
                "pay_order_count": _to_int(row.get("pay_order_count_text")),
                "published_at_text": row.get("published_at_text", ""),
                "hrefs": row.get("hrefs") or [],
            }
        )
    return normalized


async def _scroll_once(page) -> None:
    await page.evaluate(
        """() => {
            const candidates = [
                document.querySelector('.d-table__body'),
                document.querySelector('.d-table__content'),
                document.querySelector('[class*="table"] [class*="body"]'),
                document.scrollingElement,
                document.documentElement,
                document.body,
            ].filter(Boolean);
            for (const el of candidates) {
                try {
                    el.scrollTop = (el.scrollTop || 0) + 700;
                } catch (_) {}
            }
            window.scrollBy(0, 700);
        }"""
    )
    await page.mouse.wheel(0, 700)
    await page.wait_for_timeout(900)


def _dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = f"{row.get('title')}|{row.get('published_at_text')}"
        if key not in deduped:
            deduped[key] = row
    return list(deduped.values())


async def scrape_notes(account_name: str | None, limit: int, max_scrolls: int, timeout: int, keep_open: bool) -> dict[str, Any]:
    from playwright.async_api import async_playwright

    profile_dir = _profile_dir(account_name)
    async with async_playwright() as playwright:
        browser, context, owns_browser = await _launch_visible_profile(playwright, profile_dir)
        page = context.pages[0] if context.pages else await context.new_page()
        await page.bring_to_front()
        await page.goto(NOTE_LIST_URL, wait_until="domcontentloaded", timeout=30000)

        ready, error = await _wait_note_list_ready(page, timeout)
        if not ready:
            if owns_browser and not keep_open:
                await browser.close()
            return {"ok": False, "error": error, "url": page.url, "profile_dir": str(profile_dir)}

        collected: list[dict[str, Any]] = []
        idle_rounds = 0
        last_count = 0
        for _ in range(max_scrolls + 1):
            collected = _dedupe(collected + await _extract_table_rows(page))
            if len(collected) >= limit:
                collected = collected[:limit]
                break
            if len(collected) == last_count:
                idle_rounds += 1
            else:
                idle_rounds = 0
                last_count = len(collected)
            if idle_rounds >= 3:
                break
            await _scroll_once(page)

        screenshot = _default_output_dir() / f"xhs_note_monitor_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        screenshot.parent.mkdir(parents=True, exist_ok=True)
        try:
            await page.screenshot(path=str(screenshot), full_page=True)
        except Exception:
            screenshot = None

        result = {
            "ok": True,
            "url": page.url,
            "profile_dir": str(profile_dir),
            "count": len(collected),
            "notes": collected,
            "screenshot": str(screenshot) if screenshot else "",
            "scraped_at": datetime.now().isoformat(timespec="seconds"),
        }
        if owns_browser and not keep_open:
            await browser.close()
        return result


def save_result(result: dict[str, Any], output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"xhs_note_monitor_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


async def amain() -> int:
    parser = argparse.ArgumentParser(description="抓取小红书千帆笔记列表标题和笔记阅读数")
    parser.add_argument("--account-name", default=None, help="登录账号名；默认复用 xhs_default profile")
    parser.add_argument("--limit", type=int, default=50, help="最多抓取多少条")
    parser.add_argument("--max-scrolls", type=int, default=20, help="最多滚动加载次数")
    parser.add_argument("--timeout", type=int, default=90, help="等待笔记列表加载秒数")
    parser.add_argument("--output-dir", default=str(_default_output_dir()), help="结果 JSON 输出目录")
    parser.add_argument("--keep-open", action="store_true", help="抓取后保留浏览器窗口")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s - %(message)s")
    result = await scrape_notes(args.account_name, args.limit, args.max_scrolls, args.timeout, args.keep_open)
    output_path = save_result(result, Path(args.output_dir))
    db_save = None
    if result.get("ok"):
        try:
            from services.xhs_note_metrics_store import save_xhs_note_metrics

            db_save = await save_xhs_note_metrics("ark", result.get("notes", []))
        except Exception as exc:
            db_save = {"error": str(exc)[:500]}
            logger.exception("保存小红书千帆笔记监控数据失败")
    print(json.dumps({"ok": result.get("ok"), "count": result.get("count", 0), "output": str(output_path), "db_save": db_save, "error": result.get("error")}, ensure_ascii=False))
    if result.get("ok"):
        for item in result.get("notes", [])[:10]:
            print(f"{item.get('views', 0)}\t{item.get('title', '')}")
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(amain()))
