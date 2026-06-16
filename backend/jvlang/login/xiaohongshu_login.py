"""Xiaohongshu merchant-console login for product upload."""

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
logger = logging.getLogger("xhs_login")


def _safe_name(value: str | None) -> str:
    if not value:
        return "default"
    return re.sub(r"[^a-zA-Z0-9_.-]+", "_", value).strip("_") or "default"


def _profile_dir(account_name: str | None) -> str:
    local = os.environ.get("LOCALAPPDATA", os.path.expanduser("~\\AppData\\Local"))
    return str(Path(local) / "Jvlang" / "login-profiles" / f"xhs_{_safe_name(account_name)}")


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
            logger.info("复用已打开的小红书登录浏览器: port=%s", existing_port)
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
    raise RuntimeError(f"小红书商家后台登录浏览器连接超时: {last_err!r}")


async def _wait_login_ready(page, timeout_seconds: int = 180) -> bool:
    loop = asyncio.get_running_loop()
    started_at = loop.time()
    deadline = started_at + timeout_seconds
    ready_selectors = [
        "text=商品管理",
        "text=售卖中",
        "text=商品ID",
        "text=商品名称",
        "text=库存",
        "text=销量",
        "text=发布商品",
        "text=批量操作",
        ".product-title",
        ".item-sale-qty-cell",
        ".stock-cell",
    ]
    login_selectors = [
        "text=扫码登录",
        "text=手机验证码登录",
        "text=请输入手机号",
        "text=请输入验证码",
        "input[placeholder*='手机号']",
        "input[placeholder*='验证码']",
        "input[type='password']",
    ]
    while loop.time() < deadline:
        current_url = page.url.lower()
        title = ""
        try:
            title = await page.title()
        except Exception:
            pass
        if "ark.xiaohongshu.com/app-item/list" in current_url and "from=ark-login" in current_url:
            logger.info("确认小红书登录完成: url=%s title=%s", page.url, title)
            return True
        if any(key in current_url for key in ("login", "passport", "signin")):
            await asyncio.sleep(2)
            continue

        has_login_ui = False
        for selector in login_selectors:
            try:
                if await page.locator(selector).first.is_visible(timeout=800):
                    has_login_ui = True
                    break
            except Exception:
                pass
        if has_login_ui:
            await asyncio.sleep(2)
            continue

        if any(text in title for text in ("售卖中商品", "商品管理")):
            logger.info("确认小红书登录完成: url=%s title=%s", page.url, title)
            return True

        for selector in ready_selectors:
            try:
                if await page.locator(selector).first.is_visible(timeout=800):
                    logger.info("确认小红书登录完成: selector=%s url=%s title=%s", selector, page.url, title)
                    return True
            except Exception:
                pass
        await asyncio.sleep(2)
    return False


async def login_and_save_state(account_name=None, timeout_seconds: int = 180):
    """Login to Xiaohongshu merchant console and save upload storage state."""
    state_file = config.get_state_file("xhs", account_name)
    os.makedirs(os.path.dirname(state_file), exist_ok=True)
    os.makedirs(_profile_dir(account_name), exist_ok=True)

    async with async_playwright() as p:
        browser, context = await _launch_visible_context(p, _profile_dir(account_name))

        page = context.pages[0] if context.pages else await context.new_page()
        await page.bring_to_front()

        logger.info("打开小红书商家后台登录页...")
        await page.goto("https://ark.xiaohongshu.com/app-item/list/shelf", wait_until="domcontentloaded")

        logger.info("=" * 60)
        logger.info("请在浏览器中完成小红书商家后台账号登录。")
        logger.info("登录成功后会自动保存到: %s", state_file)
        logger.info("=" * 60)

        login_ok = await _wait_login_ready(page, timeout_seconds=timeout_seconds)
        if not login_ok:
            message = "未确认小红书商家后台登录完成，未保存登录态"
            current_url = page.url
            logger.warning(message)
            await browser.close()
            return {
                "ok": False,
                "error": message,
                "state_file": state_file,
                "identity": {
                    "xhs_login_confirmed": False,
                    "xhs_login_url": current_url,
                    "xhs_profile_dir": _profile_dir(account_name),
                },
            }

        await context.storage_state(path=state_file)
        logger.info("小红书商家后台登录态已保存到: %s", state_file)

        await asyncio.sleep(3)
        result = {
            "state_file": state_file,
            "identity": {
                "xhs_login_confirmed": True,
                "xhs_login_url": page.url,
                "xhs_profile_dir": _profile_dir(account_name),
            },
        }
        await browser.close()
        return result


login_xiaohongshu = login_and_save_state


if __name__ == "__main__":
    print("\n小红书商家后台登录工具")
    print("=" * 60)
    asyncio.run(login_and_save_state())
