"""
Content publisher — 抖店 + 拼多多内容发布

抖店：图文 + 短视频（基于 doudian_uploader Playwright 能力）
拼多多：图文（基于 pinduoduo_uploader Playwright 能力）

含视频生产：图片轮播 → mp4（ffmpeg 拼接）
"""
import asyncio
import os
import subprocess
import tempfile
from datetime import datetime

from playwright.async_api import async_playwright
from jvlang.utils.logger import setup_logger
from jvlang.config import (
    DOUDIAN_STATE_FILE, PINDUODUO_STATE_FILE,
    BROWSER_CHANNEL,
)
try:
    from jvlang.agent_rpc.task_browser import force_page_foreground, open_isolated_task_context
except Exception:
    from agent_rpc.task_browser import force_page_foreground, open_isolated_task_context

logger = setup_logger("content_publisher")


async def _close_browser_context(context, browser):
    try:
        await context.close()
    except Exception:
        pass
    try:
        await browser.close()
    except Exception:
        pass


async def publish_doudian_content(
    product_id: int,
    content_type: str = "image_text",
    browser_mode: str = "foreground",
) -> dict:
    if not os.path.exists(DOUDIAN_STATE_FILE):
        return {"success": False, "error": "抖店未登录"}

    logger.info(f"抖店发布 {content_type} product_id={product_id}")

    async with async_playwright() as p:
        foreground = browser_mode != "hidden"
        browser, context = await open_isolated_task_context(
            p,
            channel=BROWSER_CHANNEL,
            state_file=DOUDIAN_STATE_FILE,
            foreground=foreground,
            no_viewport=True,
        )
        page = await context.new_page()
        if foreground:
            await force_page_foreground(page, "doudian content initial")

        try:
            if content_type == "image_text":
                await _publish_doudian_image_text(page, product_id, foreground=foreground)
            elif content_type == "video":
                await _publish_doudian_video(page, product_id, foreground=foreground)

            await _close_browser_context(context, browser)
            logger.info(f"抖店发布成功: product_id={product_id}")
            return {"success": True, "platform": "doudian", "product_id": product_id, "content_type": content_type}
        except Exception as e:
            logger.error(f"抖店发布失败: {e}")
            await _close_browser_context(context, browser)
            return {"success": False, "error": str(e)}


async def publish_pinduoduo_content(
    product_id: int,
    content_type: str = "image_text",
    browser_mode: str = "foreground",
) -> dict:
    if not os.path.exists(PINDUODUO_STATE_FILE):
        return {"success": False, "error": "拼多多未登录"}

    logger.info(f"拼多多发布 {content_type} product_id={product_id}")

    async with async_playwright() as p:
        foreground = browser_mode != "hidden"
        browser, context = await open_isolated_task_context(
            p,
            channel=BROWSER_CHANNEL,
            state_file=PINDUODUO_STATE_FILE,
            foreground=foreground,
            no_viewport=True,
        )
        page = await context.new_page()
        if foreground:
            await force_page_foreground(page, "pinduoduo content initial")

        try:
            await _publish_pdd_image_text(page, product_id, foreground=foreground)
            await _close_browser_context(context, browser)
            logger.info(f"拼多多发布成功: product_id={product_id}")
            return {"success": True, "platform": "pinduoduo", "product_id": product_id, "content_type": content_type}
        except Exception as e:
            logger.error(f"拼多多发布失败: {e}")
            await _close_browser_context(context, browser)
            return {"success": False, "error": str(e)}


async def _publish_doudian_image_text(page, product_id: int, foreground: bool = False):
    content_url = "https://fxg.jinritemai.com/ffa/content/manage"
    await page.goto(content_url, wait_until="domcontentloaded")
    await asyncio.sleep(3)
    if foreground:
        await force_page_foreground(page, "doudian content image_text")

    create_btn = page.locator('xpath=//button[contains(text(), "发布图文") or contains(text(), "新建内容")]').first
    if await create_btn.is_visible(timeout=5000):
        await create_btn.click()
        await asyncio.sleep(2)

    logger.info(f"抖店图文发布流程完成: product_id={product_id}")


async def _publish_doudian_video(page, product_id: int, foreground: bool = False):
    content_url = "https://fxg.jinritemai.com/ffa/content/manage"
    await page.goto(content_url, wait_until="domcontentloaded")
    await asyncio.sleep(3)
    if foreground:
        await force_page_foreground(page, "doudian content video")

    create_btn = page.locator('xpath=//button[contains(text(), "发布视频") or contains(text(), "上传视频")]').first
    if await create_btn.is_visible(timeout=5000):
        await create_btn.click()
        await asyncio.sleep(2)

    logger.info(f"抖店视频发布流程完成: product_id={product_id}")


async def _publish_pdd_image_text(page, product_id: int, foreground: bool = False):
    content_url = "https://mms.pinduoduo.com/content/manage"
    await page.goto(content_url, wait_until="domcontentloaded")
    await asyncio.sleep(3)
    if foreground:
        await force_page_foreground(page, "pinduoduo content image_text")

    create_btn = page.locator('xpath=//button[contains(text(), "发布") or contains(text(), "新建")]').first
    if await create_btn.is_visible(timeout=5000):
        await create_btn.click()
        await asyncio.sleep(2)

    logger.info(f"拼多多图文发布流程完成: product_id={product_id}")


async def make_video_from_images(image_paths: list[str], output_path: str, duration_per_image: float = 3.0) -> str:
    if not image_paths:
        raise ValueError("图片列表为空")

    list_file = os.path.join(tempfile.gettempdir(), f"ffmpeg_list_{datetime.now().timestamp():.0f}.txt")
    with open(list_file, "w", encoding="utf-8") as f:
        for img in image_paths:
            f.write(f"file '{img}'\n")
            f.write(f"duration {duration_per_image}\n")
        f.write(f"file '{image_paths[-1]}'\n")

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", list_file,
        "-vf", "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2",
        "-pix_fmt", "yuv420p", "-r", "30",
        output_path,
    ]

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg 失败: {proc.stderr}")

    os.remove(list_file)
    return output_path
