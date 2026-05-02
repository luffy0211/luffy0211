"""
小红书笔记发布器 — 全自动发布图文笔记到创作者中心（Microsoft Edge）。

集成完整反检测体系：stealth + 人类行为 + 暖机浏览。
使用项目统一的 launch_browser(channel="msedge") + create_context(state_file=...) 模式。
便携自 xhs-automation/note/publish/playwright-publisher.js。

用法：
    from luffy.uploader.xhs_note_publisher import publish_note
    result = await publish_note(
        title="...", content="...", tags=[...], images=[...],
        state_file="...",
    )
"""

import asyncio
import logging
import os
import random
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import Page

# 双路径 import：源码下走 luffy.* 命名空间，agent 打包后走扁平结构
try:
    from luffy.anti_detect.human_input import (
        human_type, human_click, human_browse_behavior, random_delay, rand_int,
    )
    from luffy.anti_detect.warmup import warmup_session
    from luffy.utils.browser import launch_browser, create_context
    from luffy.utils.logger import setup_logger
except ImportError:
    from anti_detect.human_input import (
        human_type, human_click, human_browse_behavior, random_delay, rand_int,
    )
    from anti_detect.warmup import warmup_session
    from utils.browser import launch_browser, create_context
    from utils.logger import setup_logger

logger = setup_logger("xhs_note_publisher")

PUBLISH_URL = "https://creator.xiaohongshu.com/publish/publish"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_STATE = os.path.join(ROOT, "luffy", "state", "xhs_note_state.json")
# 截图含登录会话，必须放在 results 之外，且加入 .gitignore
DEBUG_DIR = os.path.join(ROOT, "data", "debug_screenshots")


async def _attach_product(page: Page, product_id: str = None, product_name: str = None) -> bool:
    """关联商品卡（挂链接）。"""
    if not product_id and not product_name:
        logger.info("[Publisher] 未提供商品信息，跳过挂链接")
        return False

    logger.info(f"[Publisher] 关联商品: {product_id or product_name}")

    try:
        add_btn_selectors = [
            'button:has-text("添加商品")',
            '[role="button"]:has-text("添加商品")',
            ':text("添加商品")',
        ]
        add_btn = None
        for sel in add_btn_selectors:
            try:
                add_btn = await page.wait_for_selector(sel, timeout=8000)
                break
            except Exception:
                continue

        if not add_btn:
            logger.warning("[Publisher] 找不到「添加商品」按钮")
            return False

        await add_btn.scroll_into_view_if_needed()
        await random_delay(500, 1000)
        await human_click(page, add_btn)
        await asyncio.sleep(random.uniform(2, 3.5))

        search_term = product_id or (product_name or "")[:15]
        id_input = await page.wait_for_selector(
            'div[class*="d-grid-item"] div[class*="text"] input[class*="d-text"]',
            timeout=8000,
        )
        if id_input:
            await human_click(page, id_input)
            await random_delay(300, 500)
            await page.keyboard.press("Control+A")
            await random_delay(100, 200)
            await human_type(page, search_term)
            await random_delay(500, 800)
            await page.keyboard.press("Enter")
            await asyncio.sleep(random.uniform(2.5, 4))

        first_checkbox = await page.wait_for_selector(
            'div[class*="d-grid"][class*="d-checkbox"]',
            timeout=10000,
        )
        if first_checkbox:
            await first_checkbox.scroll_into_view_if_needed()
            await random_delay(300, 500)
            await page.evaluate("el => el.click()", first_checkbox)
            await random_delay(800, 1500)

        save_btn = await page.wait_for_selector(
            'button:has-text("保存"), [role="button"]:has-text("保存")',
            timeout=5000,
        )
        if save_btn:
            await page.evaluate("el => el.click()", save_btn)
            await asyncio.sleep(random.uniform(1, 2))
            logger.info("[Publisher] 商品关联成功")
            return True

    except Exception as e:
        logger.warning(f"[Publisher] 关联商品失败: {e}，继续发布")

    return False


async def publish_note(
    title: str,
    content: str,
    tags: list[str],
    images: list[str],
    state_file: str = None,
    product_id: str = None,
    product_name: str = None,
    dry_run: bool = False,
) -> dict:
    """发布一篇小红书笔记（Microsoft Edge）。

    Args:
        title: 笔记标题（最多20字）
        content: 笔记正文
        tags: 标签列表（不含#前缀会自动添加）
        images: 图片路径列表（第一张为封面，建议 3:4 比例）
        state_file: XHS 登录态 storage_state JSON 文件路径
        product_id: 平台商品ID（挂链接用）
        product_name: 商品名称（挂链接备选搜索词）
        dry_run: True 时截图但不点击发布

    Returns:
        { success: bool, url?: string, error?: string, screenshot?: string }
    """
    state = state_file or DEFAULT_STATE

    if not os.path.exists(state):
        return {"success": False, "error": f"未找到登录状态文件: {state}，请先在 Edge 中登录小红书创作者中心"}

    if not images:
        return {"success": False, "error": "没有图片"}

    logger.info("[Publisher] 启动 Edge...")

    async with __import__("playwright.async_api").async_playwright() as p:
        browser = await launch_browser(p, channel="msedge")
        context = await create_context(
            browser, state_file=state, stealth=True, no_viewport=False, browser_type="edge"
        )
        page = await context.new_page()

        try:
            # 0. 暖机浏览
            await warmup_session(page, duration="short")

            # 1. 导航到发布页
            logger.info("[Publisher] 导航到发布页...")
            await page.goto(PUBLISH_URL, wait_until="networkidle", timeout=30000)
            await asyncio.sleep(random.uniform(1, 2))

            if "login" in page.url:
                return {"success": False, "error": "登录态已过期，请重新登录"}

            await human_browse_behavior(page)

            # 1.5 切换到「图文」模式
            logger.info("[Publisher] 切换到图文模式...")
            await page.wait_for_load_state("networkidle")

            os.makedirs(DEBUG_DIR, exist_ok=True)
            await page.screenshot(path=os.path.join(DEBUG_DIR, "debug_before_switch.png"), full_page=True)

            tabs = await page.query_selector_all("div.creator-tab")
            img_text_tab = tabs[2] if len(tabs) > 2 else None
            if not img_text_tab:
                raise ValueError("找不到「上传图文」tab")
            await human_click(page, img_text_tab)
            await asyncio.sleep(random.uniform(1.5, 2.5))

            await page.screenshot(path=os.path.join(DEBUG_DIR, "debug_after_switch.png"), full_page=True)
            logger.info("[Publisher] 已切换到图文模式")

            # 2. 上传图片（逐张）
            logger.info(f"[Publisher] 上传 {len(images)} 张图片...")
            for i, img_path in enumerate(images):
                if not os.path.exists(img_path):
                    logger.warning(f"[Publisher] 图片不存在，跳过: {img_path}")
                    continue
                file_input = await page.wait_for_selector(
                    'input[type="file"]', timeout=15000, state="attached"
                )
                await file_input.set_input_files(img_path)
                logger.info(f"[Publisher]   上传 {i+1}/{len(images)}: {os.path.basename(img_path)}")
                await asyncio.sleep(random.uniform(2, 4))
            await asyncio.sleep(random.uniform(2, 3))

            # 3. 填写标题
            logger.info("[Publisher] 填写标题...")
            title_sel = 'input.d-text[placeholder*="标题"],input[placeholder*="填写标题"],input[placeholder*="标题"]'
            await page.wait_for_selector(title_sel, timeout=15000)
            title_text = title[:20] if len(title) > 20 else title
            title_el = await page.query_selector(title_sel)
            await human_click(page, title_el)
            await random_delay(400, 800)
            await human_type(page, title_text)
            await random_delay(600, 1200)

            # 4. 填写正文
            logger.info("[Publisher] 填写正文...")
            body_sel = '.tiptap.ProseMirror,div.ql-editor,div[contenteditable="true"][class*="content"]'
            await page.wait_for_selector(body_sel, timeout=15000)
            body_el = await page.query_selector(body_sel)
            await human_click(page, body_el)
            await random_delay(400, 800)
            await human_type(page, content)
            await random_delay(800, 1500)

            # 5. 添加标签
            logger.info("[Publisher] 添加标签...")
            await human_click(page, body_el)
            await page.keyboard.press("Control+End")
            await random_delay(300, 500)
            await page.keyboard.press("Enter")
            await random_delay(200, 400)
            for tag in tags[:8]:
                raw_tag = (tag if tag.startswith("#") else f"#{tag}") + " "
                await human_type(page, raw_tag, min_delay=80, max_delay=200)
                await random_delay(800, 1500)
                first_item = await page.query_selector('[class*="topic-item"], [class*="tag-item"], [class*="suggest-item"]')
                if first_item:
                    try:
                        await human_click(page, first_item)
                        await random_delay(400, 700)
                    except Exception:
                        pass

            # 5.5 滚动到底部
            logger.info("[Publisher] 滚动页面到底部...")
            await page.evaluate("""
                const containers = [
                    document.querySelector('.publish-form'),
                    document.querySelector('[class*="publish"]'),
                    document.querySelector('[class*="creator-content"]'),
                    document.querySelector('[class*="content-container"]'),
                    document.querySelector('main'),
                    document.documentElement,
                ];
                for (const c of containers) {
                    if (c && c.scrollHeight > c.clientHeight) {
                        c.scrollTo(0, c.scrollHeight);
                        return;
                    }
                }
                window.scrollTo(0, document.body.scrollHeight);
            """)
            await asyncio.sleep(random.uniform(1.5, 2.5))

            # 5.6 关联商品
            if product_id or product_name:
                await _attach_product(page, product_id, product_name)

            # 6. 截图备份
            screenshot_path = os.path.join(DEBUG_DIR, f"preview_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
            await page.screenshot(path=screenshot_path, full_page=False)
            logger.info(f"[Publisher] 截图保存: {screenshot_path}")

            if dry_run:
                logger.info("[Publisher] dryRun 模式，不点击发布")
                await browser.close()
                return {"success": True, "dry_run": True, "screenshot": screenshot_path}

            # 7. 点击发布
            logger.info("[Publisher] 点击发布...")
            all_btns = await page.query_selector_all("button")
            publish_btn = None
            for btn in all_btns:
                text = await btn.inner_text()
                text = text.strip()
                if text == "发布":
                    publish_btn = btn

            if not publish_btn:
                await browser.close()
                return {"success": False, "error": "找不到发布按钮"}

            await publish_btn.scroll_into_view_if_needed()
            await random_delay(800, 1500)
            await human_click(page, publish_btn)
            logger.info("[Publisher] 已点击发布按钮")

            # 8. 等待结果
            logger.info("[Publisher] 等待发布结果...")
            try:
                await page.wait_for_selector("text=发布成功", timeout=30000)
                logger.info("[Publisher] 发布成功")

                await asyncio.sleep(random.uniform(3, 5))
                await human_browse_behavior(page)
                await asyncio.sleep(random.uniform(8, 25))

                current_url = page.url
                await browser.close()
                return {"success": True, "url": current_url}
            except Exception:
                err_el = await page.query_selector('[class*="error"], [class*="fail"], .toast')
                err_msg = await err_el.inner_text() if err_el else "发布超时"
                logger.error(f"[Publisher] 发布失败: {err_msg}")
                await browser.close()
                return {"success": False, "error": str(err_msg)[:200]}

        except Exception as e:
            logger.error(f"[Publisher] 发布异常: {e}")
            try:
                await browser.close()
            except Exception:
                pass
            return {"success": False, "error": str(e)[:500]}
