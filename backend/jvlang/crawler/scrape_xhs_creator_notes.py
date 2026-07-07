"""Scrape Xiaohongshu creator note metrics.

Uses the local Edge login profile and opens:
https://creator.xiaohongshu.com/new/note-manager

Example:
    .\\.venv\\Scripts\\python.exe backend\\jvlang\\crawler\\scrape_xhs_creator_notes.py
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

JVLANG_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.dirname(JVLANG_DIR)
sys.path.insert(0, JVLANG_DIR)
sys.path.insert(0, BACKEND_DIR)

import config
from playwright.async_api import async_playwright


NOTE_MANAGER_URL = "https://creator.xiaohongshu.com/new/note-manager"
DEFAULT_PROFILE_NAME = "xhs_default"
PROFILE_IGNORE_NAMES = {
    "BrowserMetrics",
    "Cache",
    "Code Cache",
    "Crashpad",
    "DawnGraphiteCache",
    "DawnWebGPUCache",
    "DawnWebGPUCacheOld",
    "GrShaderCache",
    "GraphiteDawnCache",
    "GPUCache",
    "LOCK",
    "Safe Browsing Network",
    "ShaderCache",
    "SingletonCookie",
    "SingletonLock",
    "SingletonSocket",
    "Sessions",
    "lockfile",
}


def _profile_root() -> Path:
    local = os.environ.get("LOCALAPPDATA", os.path.expanduser("~\\AppData\\Local"))
    return Path(local) / "Jvlang" / "login-profiles"


def _source_profile(profile_name: str) -> Path:
    profile = Path(profile_name)
    if profile.exists():
        return profile
    return _profile_root() / profile_name


def _pick_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _existing_debug_ports(profile: Path) -> list[int]:
    if os.name != "nt":
        return []
    needle = profile.name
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


async def _connect_cdp(playwright, port: int):
    browser = await playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
    context = browser.contexts[0] if browser.contexts else await browser.new_context(
        locale="zh-CN",
        timezone_id="Asia/Shanghai",
        no_viewport=True,
    )
    return browser, context


async def _launch_or_connect_cdp(playwright, profile: Path):
    for port in _existing_debug_ports(profile):
        try:
            browser, context = await _connect_cdp(playwright, port)
            return browser, context, False
        except Exception:
            pass

    edge_exe = _find_edge_exe()
    port = _pick_port()
    profile.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(
        [
            edge_exe,
            f"--remote-debugging-port={port}",
            f"--user-data-dir={profile}",
            "--no-first-run",
            "--no-default-browser-check",
            "--start-maximized",
            "--disable-blink-features=AutomationControlled",
            "--disable-infobars",
            NOTE_MANAGER_URL,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    last_error: Exception | None = None
    for _ in range(80):
        await asyncio.sleep(0.5)
        try:
            browser, context = await _connect_cdp(playwright, port)
            return browser, context, True
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"连接小红书创作者中心 Edge 超时: {last_error!r}")


def _ignore_profile_files(_: str, names: list[str]) -> list[str]:
    return [
        name
        for name in names
        if name in PROFILE_IGNORE_NAMES or name.endswith(("-journal", "-shm", "-wal"))
    ]


def _copy_profile(profile_name: str) -> tuple[Path, Path]:
    source = _source_profile(profile_name)
    if not source.exists():
        raise FileNotFoundError(f"Edge profile not found: {source}")

    temp_root = Path(tempfile.mkdtemp(prefix="xhs_creator_profile_"))
    copied = temp_root / "profile"
    shutil.copytree(source, copied, ignore=_ignore_profile_files)
    return temp_root, copied


def _default_output_path() -> Path:
    output_dir = Path(config.PROJECT_DIR) / "data" / "xhs_creator_notes"
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir / f"xhs_creator_notes_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"


def _number(value: str | None) -> int:
    if not value:
        return 0
    text = value.strip().replace(",", "")
    if text in {"-", "--"}:
        return 0
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)([wW万]?)", text)
    if not match:
        return 0
    number = float(match.group(1))
    if match.group(2) in {"w", "W", "万"}:
        number *= 10000
    return int(number)


def _parse_note_lines(lines: list[str]) -> list[dict[str, Any]]:
    notes: list[dict[str, Any]] = []
    date_pattern = re.compile(r"^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}$")

    for index, line in enumerate(lines):
        if not date_pattern.match(line):
            continue
        if index == 0:
            continue

        title = lines[index - 1].strip()
        if not title or title in {"首页", "笔记管理", "数据看板", "发布笔记"}:
            continue

        metric_lines = lines[index + 1 : index + 6]
        metrics = [_number(item) for item in metric_lines]
        if not metric_lines:
            continue

        notes.append(
            {
                "title": title,
                "published_at": line,
                "views": metrics[0] if len(metrics) > 0 else 0,
                "likes": metrics[1] if len(metrics) > 1 else 0,
                "comments": metrics[2] if len(metrics) > 2 else 0,
                "collects": metrics[3] if len(metrics) > 3 else 0,
                "shares": metrics[4] if len(metrics) > 4 else 0,
                "raw_metrics": metric_lines,
            }
        )

    deduped: dict[tuple[str, str], dict[str, Any]] = {}
    for note in notes:
        deduped.setdefault((note["title"], note["published_at"]), note)
    return list(deduped.values())


async def _scroll_note_manager(page, scrolls: int) -> None:
    for delta in [700] * scrolls + [-700 * scrolls]:
        await page.mouse.wheel(0, delta)
        await page.wait_for_timeout(700)


async def scrape_notes(profile_name: str, headless: bool, scrolls: int, profile_mode: str) -> dict[str, Any]:
    temp_root: Path | None = None
    owns_context = True
    if profile_mode == "cdp":
        profile = _source_profile(profile_name)
        if not profile.exists():
            return {
                "ok": False,
                "error": f"Edge profile not found: {profile}",
                "url": NOTE_MANAGER_URL,
                "notes": [],
            }
    elif profile_mode == "copy":
        try:
            temp_root, profile = _copy_profile(profile_name)
        except (PermissionError, shutil.Error) as exc:
            return {
                "ok": False,
                "error": (
                    "profile is locked. Close the Edge window using this XHS profile, "
                    "then run again, or use --profile-mode direct after closing it."
                ),
                "detail": str(exc)[:1000],
                "url": NOTE_MANAGER_URL,
                "notes": [],
            }
    else:
        profile = _source_profile(profile_name)
        if not profile.exists():
            return {
                "ok": False,
                "error": f"Edge profile not found: {profile}",
                "url": NOTE_MANAGER_URL,
                "notes": [],
            }

    try:
        async with async_playwright() as playwright:
            browser = None
            if profile_mode == "cdp":
                try:
                    browser, context, owns_context = await _launch_or_connect_cdp(playwright, profile)
                except Exception as exc:
                    return {
                        "ok": False,
                        "error": "failed to connect Edge CDP with the selected profile.",
                        "detail": str(exc)[:1000],
                        "url": NOTE_MANAGER_URL,
                        "notes": [],
                    }
            else:
                try:
                    context = await playwright.chromium.launch_persistent_context(
                        str(profile),
                        headless=headless,
                        channel=config.BROWSER_CHANNEL,
                        locale="zh-CN",
                        timezone_id="Asia/Shanghai",
                        no_viewport=True,
                        args=[
                            "--start-maximized",
                            "--disable-blink-features=AutomationControlled",
                            "--disable-infobars",
                        ],
                    )
                except Exception as exc:
                    return {
                        "ok": False,
                        "error": (
                            "failed to launch Edge with the selected profile. "
                            "If this profile is already open, close that Edge window first."
                        ),
                        "detail": str(exc)[:1000],
                        "url": NOTE_MANAGER_URL,
                        "notes": [],
                    }
            page = context.pages[0] if context.pages else await context.new_page()
            await page.goto(NOTE_MANAGER_URL, wait_until="domcontentloaded", timeout=60000)
            await page.wait_for_timeout(8000)

            if "login" in page.url.lower():
                if owns_context:
                    await context.close()
                return {
                    "ok": False,
                    "error": "login required",
                    "url": page.url,
                    "notes": [],
                }

            await _scroll_note_manager(page, scrolls)
            body_text = await page.locator("body").inner_text(timeout=10000)
            lines = [line.strip() for line in body_text.splitlines() if line.strip()]
            notes = _parse_note_lines(lines)

            result = {
                "ok": True,
                "url": page.url,
                "title": await page.title(),
                "profile": str(_source_profile(profile_name)),
                "scraped_at": datetime.now().isoformat(timespec="seconds"),
                "count": len(notes),
                "notes": notes,
            }
            if owns_context:
                await context.close()
            return result
    finally:
        if temp_root:
            shutil.rmtree(temp_root, ignore_errors=True)


async def amain() -> int:
    parser = argparse.ArgumentParser(description="Scrape XHS creator note titles and metrics.")
    parser.add_argument("--profile", default=DEFAULT_PROFILE_NAME, help="Edge profile name or path.")
    parser.add_argument(
        "--profile-mode",
        choices=["cdp", "copy", "direct"],
        default="cdp",
        help="cdp reuses an open Edge profile; copy avoids modifying it; direct requires the profile not already be open.",
    )
    parser.add_argument("--headless", action="store_true", help="Run browser headless.")
    parser.add_argument("--scrolls", type=int, default=3, help="Scroll rounds for lazy-loaded notes.")
    parser.add_argument("--output", default="", help="Output JSON path.")
    args = parser.parse_args()

    result = await scrape_notes(args.profile, args.headless, args.scrolls, args.profile_mode)
    output_path = Path(args.output) if args.output else _default_output_path()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    db_save = None
    if result.get("ok"):
        try:
            from services.xhs_note_metrics_store import save_xhs_note_metrics

            db_save = await save_xhs_note_metrics("creator", result.get("notes", []))
        except Exception as exc:
            db_save = {"error": str(exc)[:500]}
    print(json.dumps({"ok": result["ok"], "count": result.get("count", 0), "output": str(output_path), "db_save": db_save}, ensure_ascii=False))
    if not result["ok"]:
        print(f"error: {result.get('error')} url={result.get('url')}")
        if result.get("detail"):
            print(f"detail: {result.get('detail')}")
        return 1

    for note in result["notes"]:
        print(f"{note['views']}\t{note['title']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(amain()))
