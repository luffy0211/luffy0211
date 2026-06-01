"""千牛图文发布器 — 淘宝内容中心图文笔记自动发布。

关键：发布编辑表单在一个跨域 iframe 内
  <iframe title="发布器" src="https://huodong.taobao.com/wow/z/guang/gg_publish/qianniu-article-m?...">
  所有表单元素（上传/标题/正文/发布按钮）都在 iframe 内部。
"""

import asyncio
import os
import random
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from jvlang.utils.browser import create_context, force_page_foreground, launch_browser
    from jvlang.utils.logger import setup_logger
    from jvlang.config import BROWSER_CHANNEL
except ImportError:
    from utils.browser import create_context, force_page_foreground, launch_browser
    from utils.logger import setup_logger
    BROWSER_CHANNEL = "msedge"

from playwright.async_api import async_playwright, Page, FrameLocator

logger = setup_logger("qianniu_publisher")

CONTENT_CENTER_URL = "https://myseller.taobao.com/home.htm/content-center/home3"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_STATE = os.path.join(ROOT, "jvlang", "state", "qianniu_state.json")

# iframe 选择器
SEL_IFRAME = 'iframe[title="发布器"], iframe[src*="guangguang"]'

# ── iframe 内选择器（所有表单元素在 iframe 里） ──
SEL_UPLOAD = "#picture-upload-wrapper"
SEL_TITLE = 'input[placeholder*="标题"], input[placeholder*="吸引人"], input[placeholder*="加个标题"], input[maxlength="30"]'
SEL_BODY = '.rich-text-content[data-cangjie-content="true"]'
SEL_ADD_PRODUCT = '[class*="items-trigger"]'
SEL_PRODUCT_SEARCH = 'input[placeholder*="商品关键词"], input[placeholder*="商品ID"]'
SEL_PRODUCT_CB = ".next-checkbox-input"
SEL_PRODUCT_OK = 'button:has-text("确定")'
SEL_SUBMIT = 'button:has-text("发布内容")'
SEL_SUCCESS = 'text=发布成功'


async def _wait_frame(page: Page) -> FrameLocator:
    """等待发布 iframe 出现并返回 frame_locator。"""
    iframe_el = page.locator(SEL_IFRAME)
    await iframe_el.first.wait_for(state="attached", timeout=15000)
    await asyncio.sleep(1)
    return page.frame_locator(SEL_IFRAME)


async def _dismiss_popups(page: Page):
    for text in ["我知道了", "确定", "知道了"]:
        try:
            btn = page.locator(f'button:has-text("{text}")').first
            if await btn.is_visible(timeout=500):
                await btn.click()
                await asyncio.sleep(0.5)
        except Exception:
            pass


async def _handle_baxia(page: Page):
    try:
        dialog = page.locator("div.baxia-dialog.auto")
        if not await dialog.is_visible(timeout=800):
            return True
        logger.warning("baxia 验证码...")
        try:
            close_btn = page.locator(".baxia-dialog-close")
            if await close_btn.is_visible(timeout=300):
                await close_btn.click()
                await asyncio.sleep(1)
                return True
        except Exception:
            pass
        fl = page.frame_locator("#baxia-dialog-content")
        await fl.locator("#nc_1_n1z").wait_for(state="visible", timeout=5000)
        box = await page.locator("#baxia-dialog-content").bounding_box()
        if not box:
            return False
        w, h, bx, by = box["width"], box["height"], box["x"], box["y"]
        sx, sy = bx + w * 0.11, by + h * 0.74
        dist = w * 0.76
        await page.mouse.click(sx, sy, delay=random.randint(30, 80))
        await asyncio.sleep(random.uniform(0.08, 0.15))
        for _ in range(random.randint(3, 5)):
            await page.mouse.move(sx + random.uniform(-6, 6), sy + random.uniform(-5, 5), steps=random.randint(8, 14))
            await asyncio.sleep(random.uniform(0.03, 0.10))
        await page.mouse.move(sx, sy, steps=random.randint(3, 6))
        await asyncio.sleep(random.uniform(0.05, 0.12))
        await page.mouse.down()
        await asyncio.sleep(random.uniform(0.08, 0.2))
        steps = random.randint(42, 62)
        for i in range(steps + 1):
            p = i / steps
            eased = 1 - (1 - p) ** 2
            x = sx + dist * eased + random.uniform(-1.5, 1.5)
            y = sy + random.uniform(-3.0, 3.0)
            await page.mouse.move(x, y, steps=1)
            await asyncio.sleep(0.006 + 0.018 * eased + random.uniform(-0.003, 0.003))
        await asyncio.sleep(random.uniform(0.12, 0.28))
        await page.mouse.up()
        await asyncio.sleep(2)
        return not await dialog.is_visible(timeout=1000)
    except Exception as e:
        logger.error(f"baxia: {e}")
        return True


async def publish_image_text(
    title: str,
    content: str,
    images: list[str],
    state_file: str = None,
    product_keyword: str = None,
    dry_run: bool = False,
    browser_mode: str = "foreground",
) -> dict:
    state = state_file or DEFAULT_STATE
    if not os.path.exists(state):
        return {"ok": False, "error": f"未找到登录状态: {state}"}
    if not images:
        return {"ok": False, "error": "没有图片"}
    if len(images) > 9:
        images = images[:9]

    logger.info(f"[千牛发布] 标题={title[:20]}... 图片={len(images)}张")

    async with async_playwright() as p:
        foreground = browser_mode != "hidden"
        browser = await launch_browser(p, channel=BROWSER_CHANNEL, foreground=foreground)
        context = await create_context(browser, state_file=state, no_viewport=True)
        page = await context.new_page()
        if foreground:
            await force_page_foreground(page, "qianniu image_text initial")

        try:
            # ====== 1. 导航 ======
            logger.info("[千牛] 1/7 导航到内容中心")
            await page.goto(CONTENT_CENTER_URL, wait_until="domcontentloaded", timeout=30000)
            if foreground:
                await force_page_foreground(page, "qianniu image_text content")
            await asyncio.sleep(3)
            await _dismiss_popups(page)
            await _handle_baxia(page)

            # ====== 2. 点击「发图文」 ======
            logger.info("[千牛] 2/7 点击发图文")
            # 等主页加载 — 千牛 SPA 慢，多等几秒
            await asyncio.sleep(3)
            pub_btn = None
            for sel in [
                'p:text-is("发图文")',
                'p:has-text("发图文")',
                '[data-autolog-container="publish_article"]',
                '[data-autolog*="article"]',
                'div:text-is("发图文")',
                'text=发图文',
            ]:
                btn = page.locator(sel).first
                try:
                    await btn.wait_for(state="visible", timeout=5000)
                    t = (await btn.text_content() or "").strip()
                    if "视频" not in t:
                        pub_btn = btn
                        logger.info(f"[千牛] 按钮: {sel}")
                        break
                except Exception:
                    continue
            if not pub_btn:
                # 诊断：看当前 URL + 用 JS 找页面上所有含"图文"的元素
                current_url = page.url
                logger.warning(f"[千牛] 当前URL: {current_url[:120]}")
                # JS 搜索
                found = await page.evaluate("""() => {
                    const all = document.querySelectorAll('*');
                    const hits = [];
                    for (const el of all) {
                        const t = (el.textContent || '').trim();
                        if (t === '发图文' || t.includes('图文')) {
                            hits.push({tag: el.tagName, cls: el.className?.slice?.(0,80) || '', text: t.slice(0,40), visible: el.offsetParent !== null});
                            if (hits.length > 20) break;
                        }
                    }
                    return hits;
                }""")
                logger.warning(f"[千牛] 页面含'图文'元素: {found[:10]}")
                ss = os.path.join(os.path.dirname(state), "..", "data", "debug_screenshots", "qianniu_debug.png")
                os.makedirs(os.path.dirname(ss), exist_ok=True)
                await page.screenshot(path=ss, full_page=True, timeout=10000)
                return {"ok": False, "error": f"找不到发图文按钮, url={current_url[:80]}"}
            await pub_btn.click()
            await asyncio.sleep(3)

            # 切换到新标签页
            pages = context.pages
            if len(pages) > 1:
                page = pages[-1]
                await page.wait_for_load_state("domcontentloaded")
                logger.info("[千牛] 已切换到发布页")
            await asyncio.sleep(3)
            await _dismiss_popups(page)
            await _handle_baxia(page)

            # ====== 核心：进入 iframe ======
            logger.info("[千牛] 等待发布 iframe...")
            f = await _wait_frame(page)
            logger.info("[千牛] 已进入 iframe")

            # ====== 3. 上传图片 ======
            logger.info("[千牛] 3/7 上传图片")
            try:
                await f.locator(SEL_UPLOAD).wait_for(state="visible", timeout=15000)
            except Exception:
                await asyncio.sleep(3)

            for img_path in images:
                async with page.expect_file_chooser() as fc_info:
                    trig = f.locator(SEL_UPLOAD).first
                    await trig.click()
                fc = await fc_info.value
                await fc.set_files(img_path)
                logger.info(f"[千牛]   <- {os.path.basename(img_path)[:40]}")
                await asyncio.sleep(2)
            logger.info(f"[千牛] 上传完成: {len(images)} 张")
            await asyncio.sleep(2)

            # ====== 4. 填标题 ======
            logger.info(f"[千牛] 4/7 标题: {title[:30]}")
            ti = f.locator(SEL_TITLE)
            await ti.wait_for(state="visible", timeout=10000)
            await ti.click()
            await ti.fill(title[:30])
            await asyncio.sleep(0.5)

            # ====== 5. 填正文 ======
            logger.info("[千牛] 5/7 填正文")
            editor = f.locator(SEL_BODY)
            await editor.wait_for(state="visible", timeout=10000)
            await editor.click()
            await asyncio.sleep(0.3)
            await page.keyboard.press("Control+a")
            await page.keyboard.press("Backspace")
            await asyncio.sleep(0.2)
            await page.keyboard.type(content, delay=random.randint(20, 60))
            await page.keyboard.press("Enter")
            logger.info(f"[千牛] 正文 {len(content)} 字")
            await asyncio.sleep(1)

            # ====== 6. 添加商品（可选） ======
            if product_keyword:
                logger.info(f"[千牛] 6/7 添加商品: {product_keyword}")
                try:
                    add = f.locator(SEL_ADD_PRODUCT)
                    await add.wait_for(state="visible", timeout=5000)
                    await add.click()
                    await asyncio.sleep(1)
                    si = f.locator(SEL_PRODUCT_SEARCH)
                    await si.wait_for(state="visible", timeout=5000)
                    await si.click()
                    await si.fill(product_keyword)
                    await asyncio.sleep(2)
                    cb = f.locator(SEL_PRODUCT_CB).first
                    if await cb.is_visible(timeout=5000):
                        await cb.check()
                        await asyncio.sleep(0.5)
                    cfm = f.locator(SEL_PRODUCT_OK)
                    if await cfm.is_visible(timeout=3000):
                        await cfm.click()
                        logger.info("[千牛] 商品已关联")
                        await asyncio.sleep(1)
                except Exception as e:
                    logger.warning(f"[千牛] 添加商品失败: {e}")

            # ====== 7. 发布 ======
            if dry_run:
                logger.info("[千牛] 7/7 dry_run — 截图")
                ss_dir = os.path.join(os.path.dirname(state), "..", "data", "debug_screenshots")
                os.makedirs(ss_dir, exist_ok=True)
                ss = os.path.join(ss_dir, f"qianniu_{datetime.now().strftime('%m%d_%H%M%S')}.png")
                await page.screenshot(path=ss, full_page=True)
                logger.info(f"[千牛] 截图: {ss}")
                await browser.close()
                return {"ok": True, "dry_run": True, "screenshot": ss}

            logger.info("[千牛] 7/7 点击发布")
            submit = f.locator(SEL_SUBMIT)
            await submit.wait_for(state="visible", timeout=10000)
            await asyncio.sleep(random.uniform(0.5, 1.0))
            await submit.click()

            # 等待成功（在 iframe 内或主文档都可能）
            try:
                await f.locator(SEL_SUCCESS).wait_for(state="visible", timeout=30000)
                logger.info("[千牛] 发布成功!")
            except Exception:
                try:
                    await page.locator(SEL_SUCCESS).wait_for(state="visible", timeout=10000)
                    logger.info("[千牛] 发布成功! (主文档)")
                except Exception:
                    logger.warning("[千牛] 未检测到成功提示，检查页面状态")

            await asyncio.sleep(2)
            await browser.close()
            return {"ok": True, "published_at": datetime.now().isoformat()}

        except Exception as e:
            logger.error(f"[千牛] 失败: {e}")
            try:
                await browser.close()
            except Exception:
                pass
            return {"ok": False, "error": str(e)[:500]}
