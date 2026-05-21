"""
视频号小店登录 — 独立浏览器扫码，和抖店登录完全一样的模式
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright
import config

import logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger("shipinhao_login")


async def login_and_save_state(account_name=None):
    """视频号小店扫码登录并保存状态（和抖店登录完全一致的模式）"""
    state_file = config.get_state_file("shipinhao", account_name)
    os.makedirs(os.path.dirname(state_file), exist_ok=True)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            channel=config.BROWSER_CHANNEL,
            args=["--start-maximized"],
        )
        context = await browser.new_context(
            no_viewport=True,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        )
        page = await context.new_page()

        logger.info("打开视频号小店后台...")
        await page.goto("https://channels.weixin.qq.com/shop")

        logger.info("=" * 60)
        logger.info("请在浏览器中完成登录（扫码或账号密码）")
        logger.info("登录成功后，脚本会自动保存登录状态")
        logger.info("最长等待 120 秒...")
        logger.info("=" * 60)

        login_ok = False
        try:
            # 登录成功后会跳转到后台首页，检测后台特征元素
            await page.wait_for_selector(
                ".sidebar, .menu, .goods-list, .product-list, "
                "[class*='goods'], [class*='product'], [class*='header'], "
                "[class*='nav'], [class*='tab'], [class*='shop-name']",
                timeout=120000,
                state="attached",
            )
            logger.info("✓ 检测到登录成功！")
            login_ok = True
        except Exception as e:
            logger.warning(f"自动检测超时: {e}")

        await asyncio.sleep(3)

        if login_ok:
            try:
                await context.storage_state(path=state_file)
                logger.info(f"✓ 登录状态已保存到: {state_file}")
            except Exception as e:
                logger.error(f"保存状态失败: {e}")
        else:
            logger.warning("登录未完成，不保存状态文件")

        await asyncio.sleep(3)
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
