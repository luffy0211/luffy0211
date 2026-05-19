import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright
from jvlang.utils.browser import launch_browser
from jvlang.utils.logger import setup_logger
from jvlang.config import BROWSER_CHANNEL, STATE_DIR, get_state_file

logger = setup_logger("shipinhao_login")


async def _wait_login_success(page) -> bool:
    """轮询检测登录成功（URL 离开 login/passport 页面）"""
    try:
        for i in range(120):
            await asyncio.sleep(1)
            url = page.url
            # 已离开登录页 或 进入了后台管理页
            is_logged_in = (
                ("login" not in url and "passport" not in url)
                or "store.weixin.qq.com/shop" in url
                or "channels.ec" in url  # 视频号电商后台
            )
            if is_logged_in:
                logger.info(f"[{i}s] 检测到登录成功: url={url[:100]}")
                return True
    except Exception:
        pass
    return False


async def login_and_save_state(account_name=None):
    """视频号小店登录并保存浏览器状态"""
    state_file = get_state_file("shipinhao", account_name)
    os.makedirs(STATE_DIR, exist_ok=True)

    async with async_playwright() as p:
        browser = await launch_browser(p, channel=BROWSER_CHANNEL)
        context = await browser.new_context(no_viewport=True)
        page = await context.new_page()

        logger.info("正在打开视频号小店后台...")
        await page.goto("https://store.weixin.qq.com/shop/goods/entry")
        logger.info("请在浏览器中完成登录（扫码或账号密码），完成后可手动关闭浏览器自动保存")

        close_event = asyncio.create_task(browser.wait_for_event("close"))
        auto_detect = asyncio.create_task(_wait_login_success(page))

        done, pending = await asyncio.wait(
            [close_event, auto_detect],
            timeout=600,  # 最长 10 分钟
            return_when=asyncio.FIRST_COMPLETED,
        )

        # 取消未完成的任务
        for task in pending:
            task.cancel()

        login_ok = True  # 无论是检测到还是手动关闭，都保存
        if auto_detect in done:
            logger.info("自动检测到登录成功！")
        elif close_event in done:
            logger.info("浏览器已关闭，正在保存登录状态...")
        else:
            logger.info("等待超时，强制保存")

        if login_ok:
            try:
                await context.storage_state(path=state_file)
                logger.info(f"状态已保存到 {state_file}")
            except Exception as e:
                logger.error(f"保存状态失败: {e}")
        else:
            logger.warning("登录未完成，不保存状态文件")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(login_and_save_state())
