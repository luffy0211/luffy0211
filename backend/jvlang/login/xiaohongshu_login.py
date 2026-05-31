"""Xiaohongshu merchant-console login for product upload."""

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
logger = logging.getLogger("xhs_login")


def _safe_name(value: str | None) -> str:
    if not value:
        return "default"
    return re.sub(r"[^a-zA-Z0-9_.-]+", "_", value).strip("_") or "default"


def _profile_dir(account_name: str | None) -> str:
    local = os.environ.get("LOCALAPPDATA", os.path.expanduser("~\\AppData\\Local"))
    return str(Path(local) / "Jvlang" / "login-profiles" / f"xhs_{_safe_name(account_name)}")


async def _wait_login_ready(page, timeout_seconds: int = 180) -> bool:
    deadline = asyncio.get_running_loop().time() + timeout_seconds
    selectors = [
        "[class*='avatar']",
        "[class*='user']",
        "[class*='header']",
        "text=商品",
        "text=店铺",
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
    """Login to Xiaohongshu merchant console and save upload storage state."""
    state_file = config.get_state_file("xhs", account_name)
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

        logger.info("打开小红书商家后台登录页...")
        await page.goto("https://ark.xiaohongshu.com/app-item/list/shelf", wait_until="domcontentloaded")

        logger.info("=" * 60)
        logger.info("请在浏览器中完成小红书商家后台账号登录。")
        logger.info("登录成功后会自动保存到: %s", state_file)
        logger.info("=" * 60)

        login_ok = await _wait_login_ready(page)
        if not login_ok:
            logger.warning("未自动确认登录完成，仍会尝试保存当前登录态")

        await context.storage_state(path=state_file)
        logger.info("小红书商家后台登录态已保存到: %s", state_file)

        await asyncio.sleep(3)
        await context.close()


login_xiaohongshu = login_and_save_state


if __name__ == "__main__":
    print("\n小红书商家后台登录工具")
    print("=" * 60)
    asyncio.run(login_and_save_state())
