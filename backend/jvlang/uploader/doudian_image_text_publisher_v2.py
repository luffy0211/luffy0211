"""抖店图文发布器 v2 — 基于真实页面结构的健壮发布脚本。

2026-05-29 通过 Playwright 实地探查后重写。

页面结构（AUXO 微前端）:
  首页 → 点「图文运营」→ 内容管理页 → 点「发布图文」打开 auxo-drawer 抽屉
  抽屉内: 卡片选择(挂车/非挂车) → 上传图片 → 标题 → 正文(Slate编辑器) → 承接商品 → 发布

关键发现:
  - 正文是 Slate.js 编辑器, [contenteditable] 被其他 div 遮挡, 需 force click
  - 发布按钮要限定在 .auxo-drawer-body 内, 否则会匹配到外层「发布图文」卡片按钮
  - selectContainer 点击后会在 drawer-footer 打开商品子面板
  - CSS Modules 类名每次构建会变, 选择器必须用属性/文本匹配, 避免 hash 后缀

用法:
    from uploader.doudian_image_text_publisher_v2 import publish
    result = await publish(
        title="标题", content="正文", images=["path/to/img.jpg"],
        product_keyword="6183",  # 可选
    )
"""

import asyncio
import os
import random
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from jvlang.utils.browser import create_context, force_page_foreground, launch_browser
    from jvlang.utils.logger import setup_logger
except ImportError:
    from utils.browser import create_context, force_page_foreground, launch_browser
    from utils.logger import setup_logger

from playwright.async_api import async_playwright, Page

logger = setup_logger("doudian_pub_v2")

CONTENT_URL = "https://fxg.jinritemai.com/ffa/mshop/homepage/index"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_STATE = os.path.join(ROOT, "jvlang", "state", "doudian_state.json")
DEBUG_DIR = os.path.join(ROOT, "data", "debug_screenshots")


# ── 选择器（基于真实页面，避免 CSS Module hash） ──

# 抽屉内表单区域
DRAWER_BODY = ".auxo-drawer-body"

# 卡片: 挂车图文 / 非挂车图文
CARD_WRAPPER = '[class*="cardWrapper"]'

# 标题输入 — placeholder="请输入标题"
TITLE_INPUT = f'{DRAWER_BODY} input[placeholder="请输入标题"]'

# 图片上传 — 抽屉内的 file input
FILE_INPUT = f'{DRAWER_BODY} input[type="file"]'

# 正文编辑器 — Slate contenteditable
BODY_EDITOR = f"{DRAWER_BODY} [contenteditable]"

# 发布按钮 — 限定在抽屉内, auxo-btn-primary + 文本"发布"
SUBMIT_BTN = f'{DRAWER_BODY} button.auxo-btn-primary'

# 取消按钮
CANCEL_BTN = f'{DRAWER_BODY} button:has-text("取消")'

# 商品承接区域
SELECT_CONTAINER = f'[class*="selectContainer"]'

# 商品子面板 — 发布按钮会被 footer 替换
DRAWER_FOOTER = ".auxo-drawer-footer"
PRODUCT_SEARCH_INPUT = f'{DRAWER_FOOTER} input[placeholder*="商品"], {DRAWER_BODY} input[placeholder*="商品ID"], {DRAWER_BODY} input[placeholder*="商品"]'
PRODUCT_CONFIRM_BTN = f'{DRAWER_FOOTER} button:has-text("确定")'
PRODUCT_CANCEL_BTN = f'{DRAWER_FOOTER} button:has-text("取消")'
DEFAULT_MUSIC_KEYWORD = "轻盈质感片段"


async def _navigate(page: Page) -> bool:
    """导航首页 → 点「图文运营」进入内容管理页。"""
    logger.info("[抖店v2] 导航到首页...")
    await page.goto(CONTENT_URL, wait_until="domcontentloaded", timeout=30000)
    await asyncio.sleep(5)

    for sel in [
        'a[href*="image-text-operation"]',
        'a:has-text("图文运营")',
    ]:
        try:
            el = page.locator(sel).first
            await el.wait_for(state="visible", timeout=8000)
            await el.click()
            logger.info(f"[抖店v2] 进入内容管理, via: {sel}")
            await asyncio.sleep(3)
            return True
        except Exception:
            continue
    return False


async def _open_drawer(page: Page) -> bool:
    """点「发布图文」打开 auxo-drawer 抽屉。"""
    await asyncio.sleep(2)
    for sel in [
        'button[class*="publishCardSingle"]',
        '[class*="publishCardTitle"]',
        'button:has-text("发布图文")',
    ]:
        try:
            el = page.locator(sel).first
            await el.wait_for(state="visible", timeout=8000)
            text = (await el.text_content() or "").strip()
            logger.info(f"[抖店v2] 打开抽屉: '{text[:30]}' via {sel}")
            await el.click()
            await asyncio.sleep(3)
            return True
        except Exception:
            continue

    # JS 兜底
    r = await page.evaluate("""() => {
        const btn = document.querySelector('button[class*="publishCardSingle"]');
        if (btn) { btn.click(); return true; }
        return false;
    }""")
    if r:
        await asyncio.sleep(3)
        return True
    return False


async def _select_nolink_card(page: Page) -> bool:
    """选择「非挂车图文」卡片（不挂商品链接也可发布）。"""
    try:
        cards = page.locator(CARD_WRAPPER)
        count = await cards.count()
        for i in range(count):
            c = cards.nth(i)
            text = (await c.text_content() or "").strip()
            if "非挂车" in text:
                # 检查是否已选中
                cls = (await c.get_attribute("class") or "")
                if "cardSelected" in cls or "selected" in cls.lower():
                    logger.info("[抖店v2] 非挂车图文 已选中, 无需再点")
                    return True
                await c.click()
                logger.info("[抖店v2] 已选择非挂车图文")
                await asyncio.sleep(1)
                return True
    except Exception as e:
        logger.warning(f"[抖店v2] 选择卡片异常: {e}")
    return False


async def _upload_images(page: Page, images: list[str]) -> int:
    """上传图片到 drawer，返回成功张数。"""
    uploaded = 0
    for i, img in enumerate(images):
        if not os.path.exists(img):
            logger.warning(f"[抖店v2] 图片不存在: {img}")
            continue
        try:
            # 等待 file input
            fi = page.locator(FILE_INPUT).first
            try:
                await fi.wait_for(state="attached", timeout=5000)
                await fi.set_input_files(img)
            except Exception:
                # file_chooser 兜底: 点上传区域触发 file dialog
                async with page.expect_file_chooser() as fc_info:
                    await page.locator('[class*="batchImageUpload"]').first.click(timeout=3000)
                fc = await fc_info.value
                await fc.set_files(img)

            uploaded += 1
            logger.info(f"[抖店v2] 图片 {uploaded}/{len(images)}: {os.path.basename(img)[:40]}")
            await asyncio.sleep(random.uniform(1.5, 2.5))
        except Exception as e:
            logger.warning(f"[抖店v2] 第{i+1}张上传失败: {e}")

    return uploaded


async def _fill_title(page: Page, title: str):
    """填写标题（最多30字）。"""
    title = title[:30]
    try:
        el = page.locator(TITLE_INPUT).first
        await el.wait_for(state="visible", timeout=5000)
        await el.click()
        await asyncio.sleep(0.3)
        await page.keyboard.press("Control+a")
        await page.keyboard.type(title)
        logger.info(f"[抖店v2] 标题已填: {title}")
    except Exception as e:
        logger.warning(f"[抖店v2] 标题填写失败: {e}")


async def _fill_body(page: Page, content: str):
    """填写正文 — Slate 编辑器，需要 force click 绕过遮挡层。"""
    try:
        ed = page.locator(BODY_EDITOR).first
        await ed.wait_for(state="visible", timeout=5000)

        # Slate 编辑器被 emptyWrap / contentRight 等 div 遮挡
        # 用 evaluate 直接 focus + click
        await page.evaluate("""() => {
            const ed = document.querySelector('.auxo-drawer-body [contenteditable]');
            if (ed) {
                ed.focus();
                ed.click();
            }
        }""")
        await asyncio.sleep(0.5)

        # 清空默认内容
        await page.keyboard.press("Control+a")
        await page.keyboard.press("Backspace")
        await asyncio.sleep(0.2)

        # 逐字输入模拟人类；话题必须在输入后按 Enter 才会被页面确认。
        for part in re.split(r"(#[^\s#]+)", content):
            if not part:
                continue
            await page.keyboard.type(part, delay=random.randint(20, 60))
            if part.startswith("#"):
                await asyncio.sleep(0.3)
                await page.keyboard.down("Enter")
                await asyncio.sleep(0.05)
                await page.keyboard.up("Enter")
                await asyncio.sleep(0.4)
                logger.info(f"[抖店v2] 话题已回车确认: {part}")
        logger.info(f"[抖店v2] 正文已填 ({len(content)}字)")
    except Exception as e:
        logger.warning(f"[抖店v2] 正文填写失败: {e}")


async def _set_product(page: Page, keyword: str) -> bool:
    """设置承接商品: 点 selectContainer → 搜索 → 勾选 → 确定。"""
    logger.info(f"[抖店v2] 设置承接商品: {keyword}")

    # 1. 点击 selectContainer 打开商品面板
    try:
        sc = page.locator(SELECT_CONTAINER).first
        await sc.wait_for(state="visible", timeout=5000)
        await sc.click()
        await asyncio.sleep(2)
        logger.info("[抖店v2] 已打开商品面板")
    except Exception as e:
        logger.warning(f"[抖店v2] 打开商品面板失败: {e}")
        return False

    # 2. 搜索商品
    try:
        # 商品面板可能替换了 drawer footer, 搜索框在里面
        search_sel = 'input[placeholder*="商品"]'
        si = page.locator(search_sel).first
        await si.wait_for(state="visible", timeout=5000)
        await si.fill(keyword)
        await asyncio.sleep(2)
        logger.info(f"[抖店v2] 搜索商品: {keyword}")
    except Exception:
        # 兜底: 可能输入框在别的位置
        logger.warning("[抖店v2] 未找到商品搜索框, 尝试直接勾选")

    # 3. 勾选第一个商品行。不要点表头 checkbox，否则会全选搜索结果。
    try:
        cb = page.locator('.ecom-table-row input[type="checkbox"], tr input[type="checkbox"]').first
        await cb.wait_for(state="visible", timeout=5000)
        await cb.check()
        await asyncio.sleep(0.5)
        logger.info("[抖店v2] 已勾选商品")
    except Exception as e:
        logger.warning(f"[抖店v2] 勾选商品失败: {e}")
        return False

    # 4. 右侧已选商品需要设置主推，否则会提示「请设置视频同款主推」
    try:
        primary_link = page.get_by_text("设置主推", exact=True).last
        await primary_link.wait_for(state="visible", timeout=5000)
        await primary_link.click(force=True)
        await asyncio.sleep(1)
        logger.info("[抖店v2] 已设置主推商品")
    except Exception as e:
        logger.warning(f"[抖店v2] Playwright 设置主推失败: {e}")
        try:
            clicked_primary = await page.evaluate("""() => {
                const isVisible = (el) => {
                    const rect = el.getBoundingClientRect();
                    const style = window.getComputedStyle(el);
                    return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
                };
                const nodes = Array.from(document.querySelectorAll('*'));
                const target = nodes.reverse().find((el) => isVisible(el) && (el.textContent || '').trim() === '设置主推');
                if (!target) return false;
                const clickable = target.closest('button,a,[role="button"]') || target.parentElement || target;
                clickable.click();
                return true;
            }""")
            if clicked_primary:
                await asyncio.sleep(1)
                logger.info("[抖店v2] 已设置主推商品(JS兜底)")
            else:
                logger.warning("[抖店v2] 未找到「设置主推」，继续尝试确定")
        except Exception as js_e:
            logger.warning(f"[抖店v2] JS 设置主推失败: {js_e}")

    # 5. 点确定。优先限定 footer，失败时按可见文本兜底。
    try:
        ok = page.locator(PRODUCT_CONFIRM_BTN).first
        await ok.wait_for(state="visible", timeout=5000)
        await ok.click()
        await asyncio.sleep(1.5)
        logger.info("[抖店v2] 商品已关联")
        return True
    except Exception as e:
        logger.warning(f"[抖店v2] footer 确定失败: {e}")

    try:
        clicked_ok = await page.evaluate("""() => {
            const isVisible = (el) => {
                const rect = el.getBoundingClientRect();
                const style = window.getComputedStyle(el);
                return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
            };
            const buttons = Array.from(document.querySelectorAll('button'));
            const ok = buttons.reverse().find((el) => isVisible(el) && (el.textContent || '').trim() === '确定');
            if (!ok) return false;
            ok.click();
            return true;
        }""")
        if clicked_ok:
            await asyncio.sleep(1.5)
            logger.info("[抖店v2] 商品已关联(JS兜底)")
            return True
    except Exception as e:
        logger.warning(f"[抖店v2] JS 确定失败: {e}")

    return False


async def _select_music(page: Page, keyword: str = DEFAULT_MUSIC_KEYWORD) -> bool:
    """选择发布必填音乐：添加音乐 -> 更多 -> 搜索音乐 -> 选择第一个结果。"""
    logger.info(f"[抖店v2] 选择音乐: {keyword}")

    async def _scroll_drawer_bottom() -> None:
        try:
            await page.locator(DRAWER_BODY).evaluate("(el) => { el.scrollTop = el.scrollHeight; }")
            await asyncio.sleep(0.5)
        except Exception:
            pass

    async def _click_by_text(tokens: list[str], scope: str, label: str, timeout: int = 2500) -> bool:
        selectors = []
        for token in tokens:
            selectors.extend([
                f'{scope} text={token}',
                f'{scope} button:has-text("{token}")',
                f'{scope} [role="button"]:has-text("{token}")',
                f'text={token}',
            ])
        for sel in selectors:
            try:
                el = page.locator(sel).first
                await el.wait_for(state="visible", timeout=timeout)
                await el.click()
                await asyncio.sleep(1)
                logger.info(f"[抖店v2] 已点击{label} via {sel}")
                return True
            except Exception:
                continue

        try:
            clicked = await page.evaluate("""({tokens, scopeSelector}) => {
                const visible = (el) => {
                    const r = el.getBoundingClientRect();
                    return r.width > 0 && r.height > 0;
                };
                const root = document.querySelector(scopeSelector) || document;
                const nodes = Array.from(root.querySelectorAll('*'));
                const target = nodes.find((el) => {
                    const text = (el.innerText || el.textContent || '').trim();
                    return visible(el) && tokens.some((token) => text.includes(token));
                });
                if (target) {
                    target.click();
                    return true;
                }
                return false;
            }""", {"tokens": tokens, "scopeSelector": scope})
            if clicked:
                await asyncio.sleep(1)
                logger.info(f"[抖店v2] 已点击{label}(JS兜底)")
                return True
        except Exception as e:
            logger.warning(f"[抖店v2] 点击{label}异常: {e}")
        return False

    # 1. 先点击“添加音乐/选择音乐”，页面打开音乐面板后才会出现“更多”。
    await _scroll_drawer_bottom()
    opened_music = await _click_by_text(["添加音乐", "选择音乐", "音乐"], DRAWER_BODY, "音乐入口")
    if not opened_music:
        logger.warning("[抖店v2] 未找到添加音乐按钮")
        return False

    # 2. 打开更多音乐列表。抖店音乐面板中“更多”在 tabTracker 里。
    more_opened = False
    for sel in [
        '.tabTracker-zKsg4h button.tab-Jvb1Op:has-text("更多")',
        'button.tab-Jvb1Op:has-text("更多")',
        '.tabTracker-zKsg4h button:has-text("更多")',
    ]:
        try:
            el = page.locator(sel).first
            await el.wait_for(state="visible", timeout=3000)
            await el.click()
            await asyncio.sleep(1)
            logger.info(f"[抖店v2] 已点击更多音乐 via {sel}")
            more_opened = True
            break
        except Exception:
            continue
    if not more_opened:
        # 部分页面点添加音乐后已经直接出现搜索框，所以这里失败不立即返回。
        await _click_by_text(["更多", "更多选项", "查看更多"], "body", "更多音乐", timeout=2000)

    # 3. 搜索音乐。
    search_filled = False
    for sel in [
        'input[placeholder="搜索歌名/歌手/歌词"]',
        'input[placeholder*="歌名"]',
        'input[placeholder*="搜索音乐"]',
        'input[placeholder*="搜索"]',
        '.auxo-popover input',
        '.auxo-modal input',
        f'{DRAWER_BODY} input',
    ]:
        try:
            inputs = page.locator(sel)
            count = await inputs.count()
            for i in range(count):
                el = inputs.nth(i)
                if not await el.is_visible():
                    continue
                await el.click()
                await page.keyboard.press("Control+a")
                await page.keyboard.type(keyword)
                await page.keyboard.press("Enter")
                await asyncio.sleep(2)
                logger.info(f"[抖店v2] 已搜索音乐: {keyword}")
                search_filled = True
                break
            if search_filled:
                break
        except Exception:
            continue

    if not search_filled:
        logger.warning("[抖店v2] 未找到音乐搜索输入框")
        return False

    async def _confirm_music_selection() -> bool:
        for sel in [
            '.auxo-modal button.auxo-btn-primary:has-text("确定")',
            '.auxo-modal button:has-text("确定")',
            'button.auxo-btn-primary:has-text("确定")',
        ]:
            try:
                btn = page.locator(sel).last
                await btn.wait_for(state="visible", timeout=3000)
                await btn.click()
                await asyncio.sleep(1)
                logger.info(f"[抖店v2] 已确认音乐选择 via {sel}")
                return True
            except Exception:
                continue
        logger.warning("[抖店v2] 已点音乐结果，但未找到音乐确认按钮")
        return False

    # 4. 选择第一个搜索结果，优先点包含 keyword 的结果。
    for sel in [
        f'text={keyword}',
        '[class*="music"]',
        '[class*="Music"]',
        '[class*="audio"]',
        '[class*="Audio"]',
        '[class*="song"]',
        '[class*="Song"]',
    ]:
        try:
            items = page.locator(sel)
            count = await items.count()
            for i in range(count):
                item = items.nth(i)
                if not await item.is_visible():
                    continue
                await item.click()
                await asyncio.sleep(1)
                logger.info(f"[抖店v2] 已选择音乐 via {sel}")
                return await _confirm_music_selection()
        except Exception:
            continue

    try:
        clicked = await page.evaluate("""(keyword) => {
            const visible = (el) => {
                const r = el.getBoundingClientRect();
                return r.width > 0 && r.height > 0;
            };
            const containers = Array.from(document.querySelectorAll('.auxo-popover *, .auxo-modal *, .auxo-drawer-body *'))
                .filter((el) => visible(el));
            let target = containers.find((el) => (el.innerText || el.textContent || '').includes(keyword));
            if (!target) {
                target = containers.find((el) => {
                    const text = (el.innerText || el.textContent || '').trim();
                    return text && text.length < 120 && !['搜索', '取消', '确定'].includes(text);
                });
            }
            if (target) {
                target.click();
                return true;
            }
            return false;
        }""", keyword)
        if clicked:
            await asyncio.sleep(1)
            logger.info("[抖店v2] 已选择音乐(JS兜底)")
            return await _confirm_music_selection()
    except Exception as e:
        logger.warning(f"[抖店v2] 选择音乐 JS 失败: {e}")

    logger.warning("[抖店v2] 未能选择音乐")
    return False


async def publish(
    title: str,
    content: str,
    images: list[str],
    state_file: str = None,
    product_keyword: str = "",
    music_keyword: str = DEFAULT_MUSIC_KEYWORD,
    dry_run: bool = False,
    review_seconds: int = 0,
    browser_mode: str = "foreground",
    keep_open: bool = False,
) -> dict:
    """发布图文到抖店。

    Returns:
        {ok: bool, error?: str, screenshot?: str, published_at?: str}
    """
    state = state_file or DEFAULT_STATE
    if not os.path.exists(state):
        return {"ok": False, "error": f"未找到登录状态: {state}"}
    if not images:
        return {"ok": False, "error": "没有图片"}
    if len(images) > 9:
        images = images[:9]

    logger.info(f"[抖店v2] 开始发布: {title[:20]}... ({len(images)}图)")

    async with async_playwright() as p:
        foreground = browser_mode != "hidden"
        browser = await launch_browser(p, channel="msedge", foreground=foreground)
        ctx = await create_context(browser, state_file=state, no_viewport=True)
        page = await ctx.new_page()
        if foreground:
            await force_page_foreground(page, "doudian image_text v2 initial")

        try:
            # 1. 导航 → 进入内容管理
            if not await _navigate(page):
                await browser.close()
                return {"ok": False, "error": "找不到「图文运营」入口, 登录态可能已过期"}

            # 2. 打开发布抽屉
            if not await _open_drawer(page):
                await browser.close()
                return {"ok": False, "error": "找不到「发布图文」按钮"}

            # 3. 选择非挂车图文
            await _select_nolink_card(page)

            # 4. 上传图片
            uploaded = await _upload_images(page, images)
            if uploaded == 0:
                await browser.close()
                return {"ok": False, "error": "所有图片上传失败"}

            # 5. 填标题
            if title:
                await _fill_title(page, title)

            # 6. 填正文
            if content:
                await _fill_body(page, content)

            # 7. 设置承接商品（可选）
            if product_keyword:
                await _set_product(page, product_keyword)

            # 8. 选择音乐（发布必填）
            music_ok = await _select_music(page, music_keyword)
            if not music_ok:
                logger.warning("[抖店v2] 音乐未选择，发布可能被页面拦截")

            # 9. 截图
            os.makedirs(DEBUG_DIR, exist_ok=True)
            ss_path = os.path.join(DEBUG_DIR, f"doudian_v2_{datetime.now().strftime('%m%d_%H%M%S')}.png")
            await page.screenshot(path=ss_path, full_page=True)

            if dry_run or review_seconds > 0:
                if review_seconds > 0:
                    logger.info(f"[抖店v2] 审查模式: 停留 {review_seconds}s 供人工检查, 不点击发布")
                    await asyncio.sleep(review_seconds)
                else:
                    logger.info("[抖店v2] dry_run 模式, 不发布")
                if keep_open:
                    logger.info("[抖店v2] keep_open=True, 保留浏览器窗口")
                else:
                    await browser.close()
                return {"ok": True, "dry_run": True, "review_seconds": review_seconds, "screenshot": ss_path}

            # 10. 点击发布
            logger.info("[抖店v2] 点击发布...")
            try:
                # 优先用精确选择器：drawer 内 primary 按钮
                btn = page.locator(SUBMIT_BTN).first
                await btn.wait_for(state="visible", timeout=5000)
                btn_text = (await btn.text_content() or "").strip()
                logger.info(f"[抖店v2] 发布按钮: '{btn_text}'")
                await btn.click()
            except Exception:
                # 兜底: JS 直接点
                logger.info("[抖店v2] 兜底 JS 点击发布")
                await page.evaluate("""() => {
                    const body = document.querySelector('.auxo-drawer-body');
                    if (!body) return false;
                    const btns = body.querySelectorAll('button');
                    for (const b of btns) {
                        if (b.textContent.trim() === '发布') {
                            b.click();
                            return true;
                        }
                    }
                    return false;
                }""")

            # 11. 等待结果
            await asyncio.sleep(3)
            logger.info("[抖店v2] 发布完成")
            if keep_open:
                logger.info("[抖店v2] keep_open=True, 保留浏览器窗口")
            else:
                await browser.close()
            return {"ok": True, "published_at": datetime.now().isoformat()}

        except Exception as e:
            logger.error(f"[抖店v2] 异常: {e}")
            try:
                # 异常时保存截图
                os.makedirs(DEBUG_DIR, exist_ok=True)
                err_ss = os.path.join(DEBUG_DIR, f"doudian_v2_error_{datetime.now().strftime('%m%d_%H%M%S')}.png")
                await page.screenshot(path=err_ss, full_page=True)
                logger.info(f"[抖店v2] 错误截图: {err_ss}")
            except Exception:
                pass
            try:
                await browser.close()
            except Exception:
                pass
            return {"ok": False, "error": str(e)[:500]}


# ── 直接运行测试 ──
if __name__ == "__main__":
    async def _test():
        # 找测试图片
        test_imgs = []
        for root_dir in [
            os.path.join(os.path.expanduser("~"), "Desktop", "童装"),
            os.path.join(os.path.dirname(__file__), "..", "童装图片"),
        ]:
            if os.path.isdir(root_dir):
                for f in os.listdir(root_dir)[:9]:
                    fp = os.path.join(root_dir, f)
                    if fp.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                        test_imgs.append(fp)
                if test_imgs:
                    break

        if not test_imgs:
            # 从 txt33 找
            import json
            tp = os.path.join(os.path.dirname(__file__), "txt33_products.json")
            if os.path.exists(tp):
                with open(tp, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if data and isinstance(data, list):
                        img_path = data[0].get("image_path", "")
                        if os.path.isdir(img_path):
                            test_imgs = [os.path.join(img_path, x) for x in os.listdir(img_path)[:9]
                                         if x.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))]

        if not test_imgs:
            print("没找到测试图片, 请准备图片后重试")
            return

        print(f"测试图片: {len(test_imgs)} 张")
        result = await publish(
            title="女童夏装连衣裙 韩版甜美公主裙",
            content="这款裙子太适合夏天啦！轻薄透气，宝宝穿上超可爱~",
            images=test_imgs[:9],
            product_keyword="",  # 不挂商品
            dry_run=True,  # 只截图不发布
        )
        print(result)

    asyncio.run(_test())
