"""千牛上架测试 — 单条数据"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright
from jvlang.utils.browser import launch_browser, create_context, handle_popups
from jvlang.config import QIANNIU_STATE_FILE, BROWSER_CHANNEL, QIANNIU_GOODS_URL
from jvlang.utils.logger import setup_logger

logger = setup_logger("test_qianniu")


async def main():
    if not os.path.exists(QIANNIU_STATE_FILE):
        logger.error(f"未找到千牛登录状态: {QIANNIU_STATE_FILE}")
        return

    # 读取一条测试数据
    json_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "txt33_products.json")
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    item = data["items"][0]
    logger.info(f"测试商品: {item.get('title', 'N/A')[:50]}")

    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
        context = await create_context(browser, state_file=QIANNIU_STATE_FILE, no_viewport=True)
        page = await context.new_page()

        try:
            await page.goto(QIANNIU_GOODS_URL, wait_until="domcontentloaded")
            await asyncio.sleep(3)
            logger.info(f"已打开千牛发品页: {page.url[:80]}")

            # 检查是否在登录页面
            if "login" in page.url.lower():
                logger.error("需要重新登录千牛")
                return

            logger.info("千牛发品页面加载成功，可以开始上架测试")
            # 这里可以继续加上架步骤...
            await asyncio.sleep(30)  # 保持页面给用户查看

        finally:
            await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
