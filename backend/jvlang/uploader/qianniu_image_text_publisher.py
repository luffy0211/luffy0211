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

from playwright.async_api import async_playwright, Page, Frame

logger = setup_logger("qianniu_publisher")

CONTENT_CENTER_URL = "https://myseller.taobao.com/home.htm/content-center/home3"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_STATE = os.path.join(ROOT, "jvlang", "state", "qianniu_state.json")

# iframe selector. The page also contains xdomain-storage iframes whose hash may
# include the publish URL, so runtime frame selection must check frame.url.
SEL_IFRAME = 'iframe[title="发布器"], iframe[src*="gg_publish/qianniu-article"]'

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


async def _wait_frame(page: Page) -> Frame:
    """等待真实发布 iframe 出现并返回 Frame。"""
    deadline = asyncio.get_running_loop().time() + 20
    while asyncio.get_running_loop().time() < deadline:
        for frame in page.frames:
            if "gg_publish/qianniu-article" in frame.url:
                await asyncio.sleep(1)
                return frame
        await asyncio.sleep(0.5)
    await page.locator(SEL_IFRAME).first.wait_for(state="attached", timeout=5000)
    frame = page.frame(url=lambda url: "gg_publish/qianniu-article" in url)
    if frame:
        await asyncio.sleep(1)
        return frame
    raise RuntimeError("未找到千牛发布器 iframe")


async def _wait_material_frame(page: Page) -> Frame:
    """等待千牛素材选择器 iframe。"""
    deadline = asyncio.get_running_loop().time() + 20
    while asyncio.get_running_loop().time() < deadline:
        for frame in page.frames:
            if "sucai-selector-ng" in frame.url or "sucai-selector" in frame.url or "sucai" in frame.url:
                await asyncio.sleep(1)
                return frame
        await asyncio.sleep(0.5)
    raise RuntimeError("未找到千牛素材选择器 iframe")


async def _find_frame_with_selector(page: Page, selector: str, timeout_ms: int = 15000) -> Frame:
    """Find the frame that contains a selector, polling all frames."""
    deadline = asyncio.get_running_loop().time() + timeout_ms / 1000
    while asyncio.get_running_loop().time() < deadline:
        for frame in page.frames:
            try:
                if await frame.locator(selector).count() > 0:
                    return frame
            except Exception:
                continue
        await asyncio.sleep(0.5)
    raise RuntimeError(f"未找到包含选择器的 iframe: {selector}")


async def _add_topic(page: Page, publish_frame: Frame, topic_category: str = "母婴") -> bool:
    """Add the first available topic under a category."""
    if not topic_category:
        return True

    logger.info(f"[千牛] 6/8 添加话题: {topic_category}")
    trigger_selectors = [
        '[class*="topic-v2--select"]:has-text("点击添加话题")',
        '[data-autolog-container="topic-selector-card"]',
        '[class*="topic-v2--select"]',
        'text=点击添加话题',
    ]
    clicked = False
    for sel in trigger_selectors:
        try:
            trigger = publish_frame.locator(sel).first
            await trigger.wait_for(state="visible", timeout=5000)
            await trigger.scroll_into_view_if_needed()
            await trigger.click(force=True)
            await asyncio.sleep(2)
            logger.info(f"[千牛] 已打开话题选择 via {sel}")
            clicked = True
            break
        except Exception:
            continue
    if not clicked:
        logger.warning("[千牛] 未找到添加话题入口")
        return False

    category_selectors = [
        f'li[title="{topic_category}"]',
        f'.next-menu-item:has-text("{topic_category}")',
        f'text={topic_category}',
    ]
    picked_category = False
    for sel in category_selectors:
        try:
            category = publish_frame.locator(sel).first
            await category.wait_for(state="visible", timeout=10000)
            await category.scroll_into_view_if_needed()
            await category.click(force=True)
            await asyncio.sleep(2)
            logger.info(f"[千牛] 已选择话题分类 via {sel}")
            picked_category = True
            break
        except Exception:
            continue
    if not picked_category:
        logger.warning(f"[千牛] 未找到话题分类: {topic_category}")
        return False

    selected_topic = False
    for sel in [
        '[class*="topic-card-select"]',
        '[class*="topic-card"]:has-text("作品数")',
    ]:
        try:
            cards = publish_frame.locator(sel)
            count = await cards.count()
            for i in range(count):
                card = cards.nth(i)
                if not await card.is_visible():
                    continue
                await card.scroll_into_view_if_needed()
                await card.click(force=True)
                await asyncio.sleep(1)
                logger.info(f"[千牛] 已选择话题内容 via {sel}")
                selected_topic = True
                break
            if selected_topic:
                break
        except Exception:
            continue
    if not selected_topic:
        logger.warning("[千牛] 未能选择话题内容")
        return False

    confirmed = False
    for sel in [
        'button:has-text("确认提交")',
        'button.next-btn-primary:has-text("确认提交")',
        "xpath=//button[span[text()='确认提交'] or contains(.,'确认提交')]",
    ]:
        try:
            btn = publish_frame.locator(sel).last
            await btn.wait_for(state="visible", timeout=10000)
            await btn.click(force=True)
            try:
                await publish_frame.locator(".next-dialog").first.wait_for(state="hidden", timeout=10000)
            except Exception:
                await asyncio.sleep(2)
            logger.info(f"[千牛] 话题已确认 via {sel}")
            confirmed = True
            break
        except Exception:
            continue
    if not confirmed:
        logger.warning("[千牛] 已选择话题，但未找到确认提交按钮")
        return False
    return True


async def _add_product(page: Page, publish_frame: Frame, product_keyword: str) -> bool:
    """Add a product to the Qianniu image-text post."""
    if not product_keyword:
        return True

    logger.info(f"[千牛] 6/7 添加商品: {product_keyword}")
    add_selectors = [
        '[class*="items-trigger"]:has-text("添加商品")',
        '[class*="item-trigger-text"]:has-text("添加商品")',
        'text=添加商品',
    ]
    clicked = False
    for sel in add_selectors:
        try:
            trigger = publish_frame.locator(sel).first
            await trigger.wait_for(state="visible", timeout=5000)
            await trigger.click(force=True)
            await asyncio.sleep(2)
            logger.info(f"[千牛] 已点击添加商品 via {sel}")
            clicked = True
            break
        except Exception:
            continue
    if not clicked:
        logger.warning("[千牛] 未找到添加商品入口")
        return False

    search_selector = 'input[placeholder="输入商品关键词或商品ID"], input[placeholder*="商品关键词"], input[placeholder*="商品ID"]'
    product_frame = await _find_frame_with_selector(page, search_selector, timeout_ms=20000)
    search = product_frame.locator(search_selector).first
    await search.wait_for(state="visible", timeout=10000)
    await search.click()
    await search.fill(product_keyword)
    await page.keyboard.press("Enter")
    await asyncio.sleep(3)
    logger.info("[千牛] 商品搜索完成")

    selected = False
    for sel in [
        '.next-dialog [class*="item-select"]',
        '.next-dialog [class*="item--"]:has-text("¥") .next-checkbox-input',
        '.next-dialog [class*="item--"]:has-text("¥") label:has(input[type="checkbox"])',
        '[class*="item"]:has-text("¥")',
        '[class*="Item"]:has-text("¥")',
    ]:
        try:
            items = product_frame.locator(sel)
            count = await items.count()
            for i in range(count):
                item = items.nth(i)
                if not await item.is_visible():
                    continue
                await item.click(force=True)
                await asyncio.sleep(0.8)
                logger.info(f"[千牛] 已选择商品 via {sel}")
                selected = True
                break
            if selected:
                break
        except Exception:
            continue

    if not selected:
        selected = await product_frame.evaluate("""() => {
            const visible = (el) => {
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden';
            };
            const checkbox = Array.from(document.querySelectorAll('.next-dialog [class*="item-select"], .next-dialog input[type="checkbox"], .next-dialog .next-checkbox-input'))
                .find((el) => {
                    if (!visible(el)) return false;
                    const item = el.closest('[class*="item--"], [class*="item-"]');
                    return item && (item.innerText || '').includes('¥');
                });
            if (checkbox) {
                checkbox.click();
                return true;
            }
            const rows = Array.from(document.querySelectorAll('*'))
                .filter((el) => visible(el) && (el.innerText || '').includes('¥'));
            if (rows[0]) {
                rows[0].click();
                return true;
            }
            return false;
        }""")
        if selected:
            await asyncio.sleep(0.8)
            logger.info("[千牛] 已选择商品(JS兜底)")

    if not selected:
        logger.warning("[千牛] 未能选择商品")
        return False

    confirmed = False
    for sel in [
        ".publish-content__item-v2--dialog-footer-right--10eXc-h button.next-btn-primary",
        ".next-dialog-footer button.next-btn-primary",
        "xpath=//button[span[text()='确定']]",
        'button:has-text("确定")',
        "xpath=//button[contains(@class,'next-btn-primary') and contains(.,'确定')]",
    ]:
        try:
            btn = product_frame.locator(sel).last
            await btn.wait_for(state="visible", timeout=10000)
            await btn.click(force=True)
            try:
                await product_frame.locator(".next-dialog").first.wait_for(state="hidden", timeout=8000)
            except Exception:
                await asyncio.sleep(2)
            logger.info(f"[千牛] 商品已确认 via {sel}")
            confirmed = True
            break
        except Exception:
            continue
    if not confirmed:
        logger.warning("[千牛] 已选择商品，但未找到确定按钮")
        return False
    try:
        deadline = asyncio.get_running_loop().time() + 10
        body_text = ""
        while asyncio.get_running_loop().time() < deadline:
            body_text = await publish_frame.locator("body").inner_text(timeout=3000)
            if "1/6" in body_text or product_keyword in body_text:
                break
            await asyncio.sleep(0.5)
        if "1/6" not in body_text and product_keyword not in body_text:
            logger.warning("[千牛] 商品确认后未检测到发布页回显")
            return False
    except Exception:
        pass
    return True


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
    topic_category: str = None,
    dry_run: bool = False,
    review_seconds: int = 0,
    browser_mode: str = "foreground",
    keep_open: bool = False,
) -> dict:
    state = state_file or DEFAULT_STATE
    if not os.path.exists(state):
        return {"ok": False, "error": f"未找到登录状态: {state}"}
    if not images:
        return {"ok": False, "error": "没有图片"}
    if len(images) > 9:
        images = images[:9]
    preview_mode = dry_run or review_seconds > 0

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
            await f.locator(SEL_UPLOAD).wait_for(state="visible", timeout=15000)
            await f.locator(SEL_UPLOAD).click()
            await asyncio.sleep(2)

            material_frame = await _wait_material_frame(page)
            local_upload = material_frame.locator("xpath=//button[span[text()='本地上传'] or contains(.,'本地上传')]").first
            await local_upload.wait_for(state="visible", timeout=15000)
            async with page.expect_file_chooser(timeout=30000) as fc_info:
                await local_upload.click()
            fc = await fc_info.value
            await fc.set_files(images)
            for img_path in images:
                logger.info(f"[千牛]   <- {os.path.basename(img_path)[:40]}")
            await asyncio.sleep(2)

            clicked_done = False
            for sel in [
                "xpath=//button[contains(@class,'footerBtn') and span[text()='完成']]",
                "xpath=//button[span[text()='完成']]",
                'button:has-text("完成")',
            ]:
                try:
                    ok_btn = material_frame.locator(sel).last
                    await ok_btn.wait_for(state="visible", timeout=30000)
                    await ok_btn.click()
                    await asyncio.sleep(3)
                    clicked_done = True
                    logger.info(f"[千牛] 本地上传完成 via {sel}")
                    break
                except Exception:
                    continue

            if clicked_done:
                await asyncio.sleep(2)

            # 本地上传完成后只是进入素材库，必须再选中上传后的图片。
            cards = material_frame.locator('[class*="PicList_PicturesShow_main-show"]')
            await cards.first.wait_for(state="visible", timeout=30000)
            card_count = await cards.count()
            selected_count = 0
            for i in range(min(len(images), card_count)):
                card = cards.nth(i)
                try:
                    if not await card.is_visible():
                        continue
                    await card.scroll_into_view_if_needed()
                    await card.click(position={"x": 12, "y": 12}, force=True)
                    selected_count += 1
                    await asyncio.sleep(0.2)
                except Exception as e:
                    logger.warning(f"[千牛] 选择素材图片 {i + 1} 失败: {e}")
            logger.info(f"[千牛] 已选择素材图片: {selected_count}/{len(images)}")

            confirmed_material = False
            for sel in [
                "xpath=//button[span[text()='确定']]",
                'button:has-text("确定")',
                "xpath=//button[contains(@class,'next-btn-primary') and contains(.,'确定')]",
            ]:
                try:
                    ok_btn = material_frame.locator(sel).last
                    await ok_btn.wait_for(state="visible", timeout=10000)
                    await ok_btn.click(force=True)
                    await asyncio.sleep(3)
                    confirmed_material = True
                    logger.info(f"[千牛] 素材弹窗确认 via {sel}")
                    break
                except Exception:
                    continue
            if not confirmed_material:
                confirmed_material = await material_frame.evaluate("""() => {
                    const visible = (el) => {
                        const r = el.getBoundingClientRect();
                        const s = getComputedStyle(el);
                        return r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden';
                    };
                    const buttons = Array.from(document.querySelectorAll('button'));
                    const btn = buttons.reverse().find((el) => visible(el) && (el.innerText || el.textContent || '').includes('确定'));
                    if (btn) {
                        btn.click();
                        return true;
                    }
                    return false;
                }""")
                if confirmed_material:
                    await asyncio.sleep(3)
                    logger.info("[千牛] 素材弹窗确认(JS兜底)")
            if not confirmed_material:
                logger.warning("[千牛] 已选择素材图片，但未找到素材弹窗确定按钮")
            try:
                await page.locator("iframe.c-image-space-iframe").wait_for(state="hidden", timeout=10000)
            except Exception:
                logger.warning("[千牛] 素材弹窗仍未关闭，后续填写可能被遮挡")
            for sel in [
                "xpath=//button[span[text()='确定']]",
                'button:has-text("确定")',
            ]:
                try:
                    main_confirm = page.locator(sel).first
                    if await main_confirm.count() > 0 and await main_confirm.is_visible(timeout=3000):
                        await main_confirm.click()
                        await asyncio.sleep(1)
                        logger.info(f"[千牛] 主页面确认 via {sel}")
                        break
                except Exception:
                    continue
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

            # 显式点击创作者声明单选项，避免发布时提示未选择声明。
            for sel in [
                'label:has-text("内容无需标注")',
                'span.next-radio.checked',
                'input.next-radio-input[aria-checked="true"]',
            ]:
                try:
                    radio = f.locator(sel).first
                    await radio.wait_for(state="visible", timeout=3000)
                    await radio.click(force=True)
                    await asyncio.sleep(0.5)
                    logger.info(f"[千牛] 已确认声明单选项 via {sel}")
                    break
                except Exception:
                    continue

            # ====== 6. 添加话题（可选） ======
            if topic_category:
                try:
                    if not await _add_topic(page, f, topic_category):
                        raise RuntimeError("添加话题未成功")
                except Exception as e:
                    logger.warning(f"[千牛] 添加话题失败: {e}")
                    if not preview_mode:
                        return {"ok": False, "error": f"添加话题失败: {e}"}

            # ====== 7. 添加商品（可选） ======
            if product_keyword:
                try:
                    if not await _add_product(page, f, product_keyword):
                        raise RuntimeError("添加商品未成功回显")
                except Exception as e:
                    logger.warning(f"[千牛] 添加商品失败: {e}")
                    if not preview_mode:
                        return {"ok": False, "error": f"添加商品失败: {e}"}

            # ====== 8. 发布 ======
            if preview_mode:
                if review_seconds > 0:
                    logger.info(f"[千牛] 8/8 审查模式 — 停留 {review_seconds}s 供人工检查，不点击发布")
                else:
                    logger.info("[千牛] 8/8 dry_run — 截图")
                ss_dir = os.path.join(os.path.dirname(state), "..", "data", "debug_screenshots")
                os.makedirs(ss_dir, exist_ok=True)
                ss = os.path.join(ss_dir, f"qianniu_{datetime.now().strftime('%m%d_%H%M%S')}.png")
                await page.screenshot(path=ss, full_page=True)
                logger.info(f"[千牛] 截图: {ss}")
                if review_seconds > 0:
                    await asyncio.sleep(review_seconds)
                if keep_open:
                    logger.info("[千牛] keep_open=True, 保留浏览器窗口")
                else:
                    await browser.close()
                return {"ok": True, "dry_run": True, "review_seconds": review_seconds, "screenshot": ss}

            logger.info("[千牛] 8/8 点击发布")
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
            if keep_open:
                logger.info("[千牛] keep_open=True, 异常后保留浏览器窗口")
            else:
                try:
                    await browser.close()
                except Exception:
                    pass
            return {"ok": False, "error": str(e)[:500]}
