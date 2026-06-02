"""Test doudian post-submit product-id extraction without running upload."""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from playwright.async_api import async_playwright


DEFAULT_CDP = "http://127.0.0.1:9222"
DEBUG_DIR = Path(config.PROJECT_DIR) / "debug" / "doudian-post-submit"
RPC_UPLOAD_BATCH_PATH = Path(config.PROJECT_DIR) / "agent_rpc" / "rpc_upload_batch.py"
LOCAL_DEBUG_DIR = Path(
    os.environ.get("LOCALAPPDATA", os.path.expanduser("~\\AppData\\Local"))
) / "Jvlang" / "debug" / "doudian-post-submit"
LATEST_URL_PATH = LOCAL_DEBUG_DIR / "latest-url.txt"


def _load_post_submit_extractor():
    spec = importlib.util.spec_from_file_location("rpc_upload_batch_for_test", RPC_UPLOAD_BATCH_PATH)
    if not spec or not spec.loader:
        raise RuntimeError(f"failed to load {RPC_UPLOAD_BATCH_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module._extract_doudian_current_page_product_id


_extract_doudian_current_page_product_id = _load_post_submit_extractor()


def _state_file(account_name: str | None) -> str:
    return config.get_state_file("doudian", account_name) if account_name else config.DOUDIAN_STATE_FILE


def _read_latest_url() -> str:
    if not LATEST_URL_PATH.exists():
        return ""
    return LATEST_URL_PATH.read_text(encoding="utf-8").strip()


async def _select_cdp_page(browser, url_contains: str):
    candidates = []
    for context in browser.contexts:
        for page in context.pages:
            if page.is_closed():
                continue
            url = page.url or ""
            if url_contains in url:
                candidates.append(page)
    if candidates:
        return candidates[-1]

    for context in browser.contexts:
        for page in context.pages:
            if not page.is_closed():
                return page
    return None


async def _dump_debug(page, prefix: str) -> None:
    DEBUG_DIR.mkdir(parents=True, exist_ok=True)
    safe_prefix = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in prefix)
    html_path = DEBUG_DIR / f"{safe_prefix}.html"
    screenshot_path = DEBUG_DIR / f"{safe_prefix}.png"
    meta_path = DEBUG_DIR / f"{safe_prefix}.txt"

    try:
        meta_path.write_text(f"url={page.url}\ntitle={await page.title()}\n", encoding="utf-8")
    except Exception as exc:
        meta_path.write_text(f"meta failed: {exc!r}\n", encoding="utf-8")
    try:
        html_path.write_text(await page.content(), encoding="utf-8")
    except Exception:
        pass
    try:
        await page.screenshot(path=str(screenshot_path), full_page=True)
    except Exception:
        pass
    print(f"[debug] saved: {DEBUG_DIR}")


async def _run_with_new_browser(args) -> str:
    state_file = args.state_file or _state_file(args.account)
    if not os.path.exists(state_file):
        raise FileNotFoundError(f"doudian state file not found: {state_file}")
    url = args.url or _read_latest_url()
    if not url:
        raise ValueError(f"--url is required unless --cdp is used; no cached URL at {LATEST_URL_PATH}")

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            channel=config.BROWSER_CHANNEL,
            headless=False,
            args=["--start-maximized"],
        )
        context = await browser.new_context(storage_state=state_file, no_viewport=True)
        page = await context.new_page()
        print(f"[info] opening post-submit URL: {url}")
        await page.goto(url, wait_until="domcontentloaded", timeout=args.goto_timeout)
        await page.bring_to_front()
        product_id = await _extract_doudian_current_page_product_id(page, {"title": args.title or ""}, foreground=True)
        if not product_id:
            await _dump_debug(page, "new-browser-empty-id")
        if args.close:
            await browser.close()
        else:
            print("[info] browser kept open; close it manually when done")
            while browser.is_connected():
                await asyncio.sleep(5)
        return product_id


async def _run_with_cdp(args) -> str:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.connect_over_cdp(args.cdp)
        page = await _select_cdp_page(browser, args.url_contains)
        if not page:
            raise RuntimeError("no open page found in CDP browser")
        await page.bring_to_front()
        print(f"[info] selected page: {page.url}")
        product_id = await _extract_doudian_current_page_product_id(page, {"title": args.title or ""}, foreground=True)
        if not product_id:
            await _dump_debug(page, "cdp-empty-id")
        if args.close:
            await browser.close()
        return product_id


async def main() -> int:
    parser = argparse.ArgumentParser(
        description="Skip doudian upload and test only the post-submit product-id extraction."
    )
    parser.add_argument(
        "--url",
        help=f"Final/post-submit doudian page URL to open. Defaults to cached URL: {LATEST_URL_PATH}",
    )
    parser.add_argument("--account", help="Doudian account name, for account-specific storage state.")
    parser.add_argument("--title", help="Expected product title; required to match IDs on list pages safely.")
    parser.add_argument("--state-file", help="Explicit Playwright storage_state JSON path.")
    parser.add_argument(
        "--cdp",
        nargs="?",
        const=DEFAULT_CDP,
        help="Attach to an already-open Edge CDP browser. Defaults to http://127.0.0.1:9222.",
    )
    parser.add_argument(
        "--url-contains",
        default="fxg.jinritemai.com",
        help="When using --cdp, pick the last open page whose URL contains this text.",
    )
    parser.add_argument("--goto-timeout", type=int, default=30000)
    parser.add_argument("--close", action="store_true", help="Close the test browser after the run.")
    args = parser.parse_args()

    product_id = await (_run_with_cdp(args) if args.cdp else _run_with_new_browser(args))
    print(f"PRODUCT_ID={product_id}")
    return 0 if product_id else 2


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
