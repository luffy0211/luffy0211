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
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from playwright.async_api import async_playwright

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


async def login_and_save_state(account_name=None):
    """Login to creator center and save note-publishing storage state."""
    state_file = config.get_state_file("xhs_note", account_name)
    os.makedirs(os.path.dirname(state_file), exist_ok=True)
    os.makedirs(_profile_dir(account_name), exist_ok=True)

    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=_profile_dir(account_name),
            headless=False,
            channel=config.BROWSER_CHANNEL,
            args=[
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",
                "--disable-infobars",
            ],
            ignore_default_args=["--enable-automation"],
            no_viewport=True,
            accept_downloads=True,
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
        )

        page = context.pages[0] if context.pages else await context.new_page()
        await page.bring_to_front()

        logger.info("打开小红书创作者中心登录页...")
        await page.goto("https://creator.xiaohongshu.com/publish/publish", wait_until="domcontentloaded")

        logger.info("=" * 60)
        logger.info("请在浏览器中完成小红书笔记账号登录。")
        logger.info("登录成功后会自动保存到: %s", state_file)
        logger.info("=" * 60)

        login_ok = await _wait_login_ready(page)
        if not login_ok:
            logger.warning("未自动确认登录完成，仍会尝试保存当前登录态")

        await context.storage_state(path=state_file)
        logger.info("小红书笔记登录态已保存到: %s", state_file)

        await asyncio.sleep(3)
        await context.close()


if __name__ == "__main__":
    print("\n小红书创作者中心登录工具")
    print("=" * 60)
    asyncio.run(login_and_save_state())
