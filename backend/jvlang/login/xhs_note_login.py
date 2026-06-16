"""Xiaohongshu creator-center login for note publishing.

This login is intentionally isolated from the Xiaohongshu merchant login:
- URL: creator.xiaohongshu.com
- state: xhs_note_state.json / xhs_note_<account>_state.json
- profile: %LOCALAPPDATA%/Jvlang/login-profiles/xhs_note_<account>
"""

import asyncio
import logging
import os
import re
import socket
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from playwright.async_api import async_playwright
from utils.browser import _find_edge_debug_ports_for_profile, _find_edge_exe

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("xhs_note_login")


def _safe_name(value: str | None) -> str:
    if not value:
        return "default"
    return re.sub(r"[^a-zA-Z0-9_.-]+", "_", value).strip("_") or "default"


def _profile_dir(account_name: str | None) -> str:
    local = os.environ.get("LOCALAPPDATA", os.path.expanduser("~\\AppData\\Local"))
    return str(Path(local) / "Jvlang" / "login-profiles" / f"xhs_note_{_safe_name(account_name)}")


def _pick_login_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


async def _launch_visible_context(playwright, profile_dir: str):
    edge_exe = _find_edge_exe()
    if not edge_exe:
        raise RuntimeError("未找到 Microsoft Edge")

    async def connect_context(connect_port: int):
        browser = await playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{connect_port}")
        context = browser.contexts[0] if browser.contexts else await browser.new_context(
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
            no_viewport=True,
        )
        return browser, context

    last_err = None
    for existing_port in _find_edge_debug_ports_for_profile(profile_dir):
        try:
            logger.info("复用已打开的小红书笔记登录浏览器: port=%s", existing_port)
            return await connect_context(existing_port)
        except Exception as e:
            last_err = e

    port = _pick_login_port()
    args = [
        edge_exe,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "--start-maximized",
        "--disable-blink-features=AutomationControlled",
        "--disable-infobars",
    ]
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    for _ in range(60):
        await asyncio.sleep(0.5)
        ports = [port, *_find_edge_debug_ports_for_profile(profile_dir)]
        for candidate_port in dict.fromkeys(ports):
            try:
                return await connect_context(candidate_port)
            except Exception as e:
                last_err = e
    raise RuntimeError(f"小红书笔记登录浏览器连接超时: {last_err!r}")


async def _wait_login_ready(page, timeout_seconds: int = 180) -> bool:
    deadline = asyncio.get_running_loop().time() + timeout_seconds
    selectors = [
        "[class*='avatar']",
        "[class*='user']",
        "[class*='creator']",
        "text=发布",
        "text=创作",
    ]
    while asyncio.get_running_loop().time() < deadline:
        current_url = page.url.lower()
        if not any(key in current_url for key in ("login", "passport", "signin")):
            for selector in selectors:
                try:
                    if await page.query_selector(selector):
                        return True
                except Exception:
                    pass
        await asyncio.sleep(2)
    return False


async def login_and_save_state(account_name=None, timeout_seconds: int = 180):
    """Login to creator center and save note-publishing storage state."""
    state_file = config.get_state_file("xhs_note", account_name)
    os.makedirs(os.path.dirname(state_file), exist_ok=True)
    os.makedirs(_profile_dir(account_name), exist_ok=True)

    async with async_playwright() as p:
        browser, context = await _launch_visible_context(p, _profile_dir(account_name))

        page = context.pages[0] if context.pages else await context.new_page()
        await page.bring_to_front()

        logger.info("打开小红书创作者中心登录页...")
        await page.goto("https://creator.xiaohongshu.com/publish/publish", wait_until="domcontentloaded")

        logger.info("=" * 60)
        logger.info("请在浏览器中完成小红书笔记账号登录。")
        logger.info("登录成功后会自动保存到: %s", state_file)
        logger.info("=" * 60)

        login_ok = await _wait_login_ready(page, timeout_seconds=timeout_seconds)
        if not login_ok:
            message = "未确认小红书笔记账号登录完成，未保存登录态"
            current_url = page.url
            logger.warning(message)
            await browser.close()
            return {
                "ok": False,
                "error": message,
                "state_file": state_file,
                "identity": {
                    "xhs_note_login_confirmed": False,
                    "xhs_note_login_url": current_url,
                    "xhs_note_profile_dir": _profile_dir(account_name),
                },
            }

        await context.storage_state(path=state_file)
        logger.info("小红书笔记登录态已保存到: %s", state_file)

        await asyncio.sleep(3)
        await browser.close()


if __name__ == "__main__":
    print("\n小红书创作者中心登录工具")
    print("=" * 60)
    asyncio.run(login_and_save_state())
