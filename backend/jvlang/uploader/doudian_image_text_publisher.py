"""抖店图文发布器 — 抖店内容中心 AUXO Drawer 图文自动发布。

URL: https://fxg.jinritemai.com/ffa/mshop/content/manage
表单在 auxo-drawer 抽屉弹窗内，不在新页面。
"""

import asyncio, os, random, sys, re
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

from playwright.async_api import async_playwright, Page

logger = setup_logger("doudian_publisher")

CONTENT_URL = "https://fxg.jinritemai.com/ffa/mshop/homepage/index"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_STATE = os.path.join(ROOT, "jvlang", "state", "doudian_state.json")


async def _navigate_to_image_text(page: Page) -> bool:
    """从首页点「图文运营」进入内容管理页。"""
    await page.goto(CONTENT_URL, wait_until="domcontentloaded", timeout=30000)
    await asyncio.sleep(5)

    # 点「图文运营」链接
    for sel in [
        'a[href*="image-text-operation"]',
        'a:has-text("图文运营")',
        'text=图文运营',
    ]:
        try:
            link = page.locator(sel).first
            await link.wait_for(state="visible", timeout=10000)
            await link.click()
            logger.info(f"[抖店] 点击「图文运营」: {sel}")
            await asyncio.sleep(3)
            return True
        except Exception:
            continue
    return False


async def _wait_loaded(page: Page, timeout: int = 30):
    """等 AUXO spinner 消失（页面内容渲染完）."""
    for _ in range(timeout):
        try:
            loading = page.locator(".auxo-spin-nested-loading, .auxo-spin-spinning")
            if not await loading.count():
                return True
        except:
            pass
        await asyncio.sleep(1)
    return False


async def _open_drawer(page: Page) -> bool:
    """点'发布图文'按钮打开抽屉。"""
    await _wait_loaded(page)
    await asyncio.sleep(2)

    # 优先用 Playwright 点 button（CSS Modules 类名每次构建可能不同，用模糊匹配）
    for sel in [
        'button[class*="publishCardSingle"]',
        'button[class*="publishCard"]',
        '[class*="publishCardTitle"]',
        'button:has-text("发布图文")',
    ]:
        try:
            btn = page.locator(sel).first
            await btn.wait_for(state="visible", timeout=5000)
            await btn.click()
            logger.info(f"[抖店] 点击「发布图文」: {sel}")
            await asyncio.sleep(2)
            return True
        except Exception:
            continue

    # 最后 JS 兜底
    r = await page.evaluate("""() => {
        const btn = document.querySelector('button[class*="publishCardSingle"]');
        if (btn) { btn.click(); return {found: true, via: 'publishCardSingle'}; }
        const div = document.querySelector('[class*="publishCardTitle"]');
        if (div) { div.click(); return {found: true, via: 'publishCardTitle'}; }
        return {found: false};
    }""")
    if r.get("found"):
        logger.info(f"[抖店] JS 兜底点击: {r['via']}")
        await asyncio.sleep(2)
        return True

    return False


async def _find_in_drawer(page: Page, selector: str, timeout=5000):
    """在抽屉弹窗内找元素（抽屉是一个 Portal，可能挂在 body 根下）。"""
    try:
        el = page.locator(selector).first
        await el.wait_for(state="visible", timeout=timeout)
        return el
    except:
        return None


async def publish_image_text(
    title: str, content: str, images: list[str],
    state_file: str = None, product_keyword: str = "", dry_run: bool = False,
    browser_mode: str = "foreground",
) -> dict:
    state = state_file or DEFAULT_STATE
    if not os.path.exists(state):
        return {"ok": False, "error": f"未找到状态: {state}"}
    if not images:
        return {"ok": False, "error": "没有图片"}
    if len(images) > 9:
        images = images[:9]

    logger.info(f"[抖店] {title[:20]}... {len(images)}图")

    async with async_playwright() as p:
        foreground = browser_mode != "hidden"
        browser = await launch_browser(p, channel=BROWSER_CHANNEL, foreground=foreground)
        ctx = await create_context(browser, state_file=state, no_viewport=True)
        page = await ctx.new_page()
        if foreground:
            await force_page_foreground(page, "doudian image_text initial")

        try:
            # 1. 导航首页 → 点「图文运营」进入内容管理
            logger.info("[抖店] 导航到首页")
            if not await _navigate_to_image_text(page):
                return {"ok": False, "error": "找不到「图文运营」入口"}

            # 2. 打开抽屉
            if not await _open_drawer(page):
                return {"ok": False, "error": "找不到「发布图文」按钮"}
            await asyncio.sleep(1)

            # 3. 非挂车图文
            try:
                cards = page.locator('[class*="cardWrapper"]')
                for i in range(await cards.count()):
                    c = cards.nth(i)
                    t = (await c.text_content() or "").strip()
                    if "非挂车" in t:
                        await c.click()
                        logger.info("[抖店] 非挂车图文")
                        break
                await asyncio.sleep(1)
            except:
                pass

            # 4. 上传图片
            logger.info("[抖店] 上传图片")
            for img in images:
                # 找抽屉内的 file input
                fl = page.locator('.auxo-drawer-content-wrapper input[type="file"], '
                                   '[class*="drawer"] input[type="file"], '
                                   'input[type="file"]').first
                try:
                    await fl.wait_for(state="attached", timeout=5000)
                    await fl.set_input_files(img)
                    logger.info(f"[抖店] <- {os.path.basename(img)[:30]}")
                except Exception:
                    # file_chooser 兜底
                    async with page.expect_file_chooser() as fc_info:
                        await page.locator('[class*="batchImageUpload"], [class*="upload"]').first.click()
                    fc = await fc_info.value
                    await fc.set_files(img)
                await asyncio.sleep(2)
            logger.info(f"[抖店] {len(images)}张上传完成")
            await asyncio.sleep(1)

            # 5. 标题
            ti = page.locator('input[placeholder*="标题"]').first
            await ti.wait_for(state="visible", timeout=10000)
            await ti.fill(title[:30])
            await asyncio.sleep(0.5)

            # 6. 正文
            ed = page.locator('[contenteditable]').first
            await ed.wait_for(state="visible", timeout=5000)
            await ed.click()
            await page.keyboard.press("Control+a")
            await page.keyboard.press("Backspace")
            await page.keyboard.type(content, delay=random.randint(20, 60))
            await page.keyboard.press("Enter")
            await asyncio.sleep(1)

            # 7. 设置承接商品
            if product_keyword:
                logger.info(f"[抖店] 设置承接商品: {product_keyword}")
                # 找 selectContainer-hx8wmh 或含"设置承接"的父级点击
                clicked = await page.evaluate("""() => {
                    // 1. 优先找 selectContainer class 的 div
                    const sc = document.querySelector('[class*="selectContainer"]');
                    if (sc) { sc.click(); return {via: 'selectContainer', tag: sc.tagName}; }
                    // 2. 兜底找文字"设置承接商品"的父级
                    const all = document.querySelectorAll('*');
                    for (const el of all) {
                        if ((el.textContent || '').trim() === '设置承接商品') {
                            // 找最近可点击父级
                            let p = el;
                            while (p && p.tagName !== 'BODY') {
                                if (p.tagName === 'BUTTON' || p.tagName === 'A' || p.onclick || p.getAttribute('role')==='button' || p.classList.contains('selectContainer')) {
                                    p.click(); return {via: 'parent', tag: p.tagName, cls: (p.className||'').slice(0,50)};
                                }
                                p = p.parentElement;
                            }
                            el.click(); return {via: 'self', tag: el.tagName};
                        }
                    }
                    return {via: 'not-found'};
                }""")
                logger.info(f"[抖店] 设置承接商品: {clicked}")
                await asyncio.sleep(2)

                try:
                    si = page.locator('input[placeholder*="商品ID"]').first
                    await si.wait_for(state="visible", timeout=5000)
                    await si.fill(product_keyword)
                    await asyncio.sleep(2)
                except Exception as e:
                    logger.warning(f"[抖店] 搜索异常: {e}")

                try:
                    cb = page.locator('.ecom-table-row input[type="checkbox"]').first
                    await cb.wait_for(state="visible", timeout=5000)
                    await cb.check()
                    logger.info("[抖店] 已勾选商品")
                    await asyncio.sleep(0.5)
                except Exception as e:
                    logger.warning(f"[抖店] 勾选异常: {e}")

                try:
                    ok = page.locator('button.ecom-btn-primary:has-text("确定")').first
                    await ok.wait_for(state="visible", timeout=5000)
                    await ok.click()
                    logger.info("[抖店] 商品已关联")
                    await asyncio.sleep(1)
                except Exception as e:
                    logger.warning(f"[抖店] 确定异常: {e}")

            if dry_run:
                d = os.path.join(os.path.dirname(state), "..", "data", "debug_screenshots")
                os.makedirs(d, exist_ok=True)
                ss = os.path.join(d, f"doudian_{datetime.now().strftime('%m%d_%H%M%S')}.png")
                await page.screenshot(path=ss, full_page=True)
                await browser.close()
                return {"ok": True, "dry_run": True, "screenshot": ss}

            # 7. 发布
            btn = page.locator('button:has-text("发布"):not(:has-text("取消"))').first
            await btn.wait_for(state="visible", timeout=10000)
            await asyncio.sleep(random.uniform(0.5, 1))
            await btn.click()

            await asyncio.sleep(3)
            logger.info("[抖店] 发布完成")
            await browser.close()
            return {"ok": True, "published_at": datetime.now().isoformat()}

        except Exception as e:
            logger.error(f"[抖店] {e}")
            try: await browser.close()
            except: pass
            return {"ok": False, "error": str(e)[:500]}
