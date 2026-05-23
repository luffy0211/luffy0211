"""
视频号小店登录 — BrowserSession 持久化 profile + 自动检测登录
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright
from jvlang.utils.browser import launch_browser, create_context
from jvlang.utils.logger import setup_logger
import config

logger = setup_logger("shipinhao_login")


async def _detect_login(page) -> bool:
    """轮询检测登录成功（扫码后跳转到 /shop/home 即为成功）"""
    for i in range(120):
        await asyncio.sleep(1)
        try:
            url = page.url
            if "store.weixin.qq.com/shop/" in url and url.rstrip("/") != "https://store.weixin.qq.com/shop":
                logger.info(f"[{i}s] 检测到登录成功: {url[:80]}")
                return True
        except Exception:
            pass
    return False


async def login_and_save_state(account_name=None):
    """视频号小店扫码登录 — BrowserSession 持久化 + 自动检测登录"""
    state_file = config.get_state_file("shipinhao", account_name)
    os.makedirs(os.path.dirname(state_file), exist_ok=True)

    async with async_playwright() as p:
        browser = await launch_browser(p, channel=config.BROWSER_CHANNEL, foreground=True)
        context = await create_context(browser, no_viewport=True)
        page = await context.new_page()

        logger.info("打开视频号小店后台...")
        await page.goto(config.SHIPINHAO_LOGIN_URL)

        logger.info("=" * 60)
        logger.info("请在浏览器中完成登录（扫码或账号密码）")
        logger.info("=" * 60)

        auto_task = asyncio.create_task(_detect_login(page))
        close_task = asyncio.create_task(context.wait_for_event("close"))

        done, pending = await asyncio.wait(
            [auto_task, close_task],
            timeout=600,
            return_when=asyncio.FIRST_COMPLETED,
        )
        for t in pending:
            t.cancel()

        if auto_task in done and auto_task.result():
            logger.info("自动检测到登录成功，正在保存...")
        elif close_task in done:
            logger.info("浏览器已关闭，正在保存...")
        else:
            logger.info("超时，强制保存当前状态...")

        try:
            await context.storage_state(path=state_file)
            logger.info(f"✓ 登录状态已保存到: {state_file}")
        except Exception as e:
            logger.error(f"保存状态失败: {e}")

        await browser.close()


async def login_interactive(page, context, state_file: str):
    """交互式登录（供 uploader 在状态失效时调用）"""
    logger.info("=" * 60)
    logger.info("登录状态已失效，请在浏览器中扫码重新登录")
    logger.info("最长等待 120 秒...")
    logger.info("=" * 60)

    try:
        await page.wait_for_selector(
            ".sidebar, .menu, .goods-list, .product-list, "
            "[class*='goods'], [class*='product'], [class*='header'], "
            "[class*='nav'], [class*='tab'], [class*='shop-name']",
            timeout=120000,
            state="attached",
        )
        logger.info("✓ 重新登录成功！")
        await asyncio.sleep(3)
        await context.storage_state(path=state_file)
        logger.info(f"✓ 登录状态已更新: {state_file}")
        return True
    except Exception as e:
        logger.error(f"重新登录失败: {e}")
        return False


if __name__ == "__main__":
    print("\n视频号登录工具")
    print("=" * 60)
    asyncio.run(login_and_save_state())
