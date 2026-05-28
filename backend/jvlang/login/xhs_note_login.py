"""
小红书创作者中心登录 — 保存登录态用于笔记发布。

与 xiaohongshu_login.py 的区别：
- URL: creator.xiaohongshu.com（创作者中心） vs ark.xiaohongshu.com（商家后台）
- State: xhs_note_state.json vs xiaohongshu_state.json
"""

import asyncio
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from playwright.async_api import async_playwright

logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger("xhs_note_login")


async def login_and_save_state(account_name=None):
    """小红书创作者中心登录并保存状态。"""
    state_dir = os.path.dirname(config.XHS_NOTE_STATE_FILE)
    os.makedirs(state_dir, exist_ok=True)
    state_file = config.get_state_file("xhs_note", account_name)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            channel=config.BROWSER_CHANNEL,
            args=["--start-maximized"],
        )

        context = await browser.new_context(
            no_viewport=True,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0",
        )

        page = await context.new_page()
        await page.evaluate("() => { window.moveTo(0, 0); window.resizeTo(1920, 1040); }")
        await page.bring_to_front()

        logger.info("打开小红书创作者中心...")
        await page.goto("https://creator.xiaohongshu.com/")

        logger.info("=" * 60)
        logger.info("请在浏览器中完成登录（扫码或账号密码）")
        logger.info("登录成功后，浏览器会自动保存登录状态")
        logger.info("=" * 60)

        login_ok = False
        try:
            await page.wait_for_selector(
                ".user-info, .avatar, [class*='user'], [class*='header'], [class*='creator']",
                timeout=120000,
                state="attached",
            )
            logger.info("检测到登录成功！")
            login_ok = True
        except Exception as e:
            logger.warning(f"自动检测超时: {e}")

        if login_ok:
            try:
                await context.storage_state(path=state_file)
                logger.info(f"登录状态已保存到: {state_file}")
            except Exception as e:
                logger.error(f"保存状态失败: {e}")
        else:
            logger.warning("登录未完成，不保存状态文件")

        await asyncio.sleep(3)
        await browser.close()


if __name__ == "__main__":
    print("\n小红书创作者中心登录工具")
    print("=" * 60)
    asyncio.run(login_and_save_state())
