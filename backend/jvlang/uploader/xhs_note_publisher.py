"""
小红书笔记发布器 — 全自动发布图文笔记到创作者中心。

默认使用 CloakBrowser 反检测 Chromium（源码级指纹补丁 + humanize 人类行为模拟）。
可通过 use_stealth=False 回退到 Edge persistent profile 模式。

用法：
    from jvlang.uploader.xhs_note_publisher import publish_note
    result = await publish_note(
        title="...", content="...", tags=[...], images=[...],
        state_file="...",
    )
"""

import asyncio
import os
import random
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import Page, async_playwright

# 双路径 import：源码下走 jvlang.* 命名空间，agent 打包后走扁平结构
try:
    from jvlang.utils.browser import (
        BROWSER_ARGS_SAFE,
        create_context,
        force_page_foreground,
        launch_browser,
    )
    from jvlang.utils.logger import setup_logger
except ImportError:
    from utils.browser import (
        BROWSER_ARGS_SAFE,
        create_context,
        force_page_foreground,
        launch_browser,
    )
    from utils.logger import setup_logger

logger = setup_logger("xhs_note_publisher")

PUBLISH_URL = "https://creator.xiaohongshu.com/publish/publish"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_STATE = os.path.join(ROOT, "jvlang", "state", "xhs_note_state.json")
# 截图含登录会话，必须放在 results 之外，且加入 .gitignore
DEBUG_DIR = os.path.join(ROOT, "data", "debug_screenshots")


def _browser_args_for_mode(browser_mode: str) -> list[str]:
    args = list(BROWSER_ARGS_SAFE)
    if browser_mode == "hidden":
        args.append("--window-position=-32000,-32000")
    else:
        args = ["--window-position=0,0", "--window-size=1920,1040", *args]
    return list(dict.fromkeys(args))


def _state_candidates(state_file: str | None = None) -> list[str]:
    candidates = []
    if state_file:
        candidates.append(state_file)

    try:
        from config import get_state_file
    except ImportError:
        try:
            from jvlang.config import get_state_file
        except ImportError:
            get_state_file = None

    if get_state_file:
        candidates.append(get_state_file("xhs_note"))

    candidates.append(DEFAULT_STATE)
    candidates.append(os.path.join(os.getcwd(), "state", "xhs_note_state.json"))
    candidates.append(os.path.join(os.path.dirname(sys.executable), "state", "xhs_note_state.json"))
    candidates.append(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Jvlang", "state", "xhs_note_state.json"))

    seen = set()
    unique = []
    for path in candidates:
        if not path:
            continue
        real = os.path.realpath(path)
        if real in seen:
            continue
        seen.add(real)
        unique.append(real)
    return unique


def _resolve_state_file(state_file: str | None = None) -> str | None:
    for path in _state_candidates(state_file):
        if os.path.exists(path):
            return path
    return None


def _clean_note_tags(tags: list[str]) -> list[str]:
    clean = []
    seen = set()
    for tag in tags[:8]:
        text = str(tag or "").strip().lstrip("#")
        text = "".join(text.split())
        if not text or text in seen:
            continue
        seen.add(text)
        clean.append(text)
    return clean


async def _click_topic_candidate(page: Page, tag_text: str) -> bool:
    return bool(await page.evaluate(
        """(tagText) => {
            const needle = String(tagText || '').replace(/\\s/g, '');
            if (!needle) return false;
            const selectors = [
                '[role="option"]',
                '[class*="topic"]',
                '[class*="tag"]',
                '[class*="suggest"]',
                '[class*="dropdown"]',
                '[class*="popover"]',
                '[class*="menu"]'
            ];
            const nodes = Array.from(document.querySelectorAll(selectors.join(',')));
            const visible = (el) => {
                const rect = el.getBoundingClientRect();
                const style = window.getComputedStyle(el);
                return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
            };
            const classPath = (el) => {
                const parts = [];
                let cur = el;
                while (cur && cur !== document.body) {
                    parts.push(String(cur.className || ''));
                    parts.push(String(cur.getAttribute('role') || ''));
                    cur = cur.parentElement;
                }
                return parts.join(' ');
            };
            for (const el of nodes) {
                if (!visible(el)) continue;
                const text = String(el.innerText || el.textContent || '').replace(/\\s/g, '');
                if (!text || text.length > 120) continue;
                if (!text.includes(needle) && !text.includes(`#${needle}`)) continue;
                if (!/(topic|tag|suggest|dropdown|popover|menu|option)/i.test(classPath(el))) continue;
                el.click();
                return true;
            }
            return false;
        }""",
        tag_text,
    ))


async def _fill_tags(page: Page, body_el, tags: list[str]) -> None:
    clean_tags = _clean_note_tags(tags)
    if not clean_tags:
        return

    await body_el.click()
    await page.keyboard.press("Control+End")
    await asyncio.sleep(random.uniform(0.3, 0.5))
    await page.keyboard.press("Enter")
    await asyncio.sleep(random.uniform(0.2, 0.4))

    for tag_text in clean_tags:
        await page.keyboard.type(f"#{tag_text}", delay=random.randint(20, 45))
        await asyncio.sleep(random.uniform(0.8, 1.2))

        selected = False
        try:
            selected = await _click_topic_candidate(page, tag_text)
        except Exception:
            logger.debug("[Publisher] 标签候选点击失败: %s", tag_text, exc_info=True)

        if not selected:
            try:
                await page.keyboard.press("Enter")
                selected = True
            except Exception:
                selected = False

        logger.info("[Publisher] 标签%s: #%s", "已选择" if selected else "已输入", tag_text)
        await asyncio.sleep(random.uniform(0.3, 0.6))
        await page.keyboard.press("Space")
        await asyncio.sleep(random.uniform(0.2, 0.4))


async def _attach_product(page: Page, product_id: str = None, product_name: str = None) -> bool:
    """关联商品卡（挂链接）。"""
    product_id = str(product_id or "").strip()
    if not product_id:
        logger.info("[Publisher] 未提供商品ID，跳过挂链接")
        return False

    logger.info(f"[Publisher] 关联商品ID: {product_id}")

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
        await add_btn.click()
        await asyncio.sleep(random.uniform(2, 3.5))

        search_term = product_id
        id_input = await page.wait_for_selector(
            'div[class*="d-grid-item"] div[class*="text"] input[class*="d-text"]',
            timeout=8000,
        )
        if id_input:
            await id_input.click()
            await page.keyboard.press("Control+A")
            await page.keyboard.type(search_term)
            await page.keyboard.press("Enter")
            await asyncio.sleep(random.uniform(2.5, 4))

        first_checkbox = await page.wait_for_selector(
            'div[class*="d-grid"][class*="d-checkbox"]',
            timeout=10000,
        )
        if first_checkbox:
            await first_checkbox.scroll_into_view_if_needed()
            await asyncio.sleep(random.uniform(0.3, 0.5))
            await page.evaluate("el => el.click()", first_checkbox)
            await asyncio.sleep(random.uniform(1, 1.5))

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
        try:
            await page.keyboard.press("Escape")
            await asyncio.sleep(random.uniform(0.5, 1))
        except Exception:
            pass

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
    use_stealth: bool = True,
    review_seconds: int = 0,
    browser_mode: str = "foreground",
) -> dict:
    """发布一篇小红书笔记（CloakBrowser 反检测 Chromium）。

    Args:
        title: 笔记标题（最多20字）
        content: 笔记正文
        tags: 标签列表（不含#前缀会自动添加）
        images: 图片路径列表（第一张为封面，建议 3:4 比例）
        state_file: XHS 登录态 storage_state JSON 文件路径
        product_id: 平台商品ID（挂链接用）
        product_name: 商品名称（挂链接备选搜索词）
        dry_run: True 时截图但不点击发布
        use_stealth: True 时用 CloakBrowser 反检测浏览器（默认开启）
        review_seconds: >0 时填完内容后在页面停留指定秒数再关闭（不发布）

    Returns:
        { success: bool, url?: string, error?: string, screenshot?: string }
    """
    state = _resolve_state_file(state_file)

    if not state:
        checked = " | ".join(_state_candidates(state_file)[:5])
        return {"success": False, "error": f"未找到登录状态文件，请先登录小红书创作者中心。已检查: {checked}"}

    if not images:
        return {"success": False, "error": "没有图片"}

    logger.info("[Publisher] 启动浏览器 (CloakBrowser 反检测)...")

    foreground = browser_mode != "hidden"

    async with async_playwright() as p:
        browser = await launch_browser(
            p,
            use_stealth=use_stealth,
            stealth_timezone="Asia/Shanghai",
            stealth_locale="zh-CN",
            stealth_human_preset="careful",
            args=_browser_args_for_mode(browser_mode),
        )
        context = await create_context(
            browser, state_file=state, no_viewport=False, browser_type="edge"
        )
        page = await context.new_page()
        if foreground:
            await force_page_foreground(page, "xhs note publish initial")

        try:
            # 0. 暖机浏览
            # 暖机浏览已移除

            # 1. 导航到发布页
            logger.info("[Publisher] 导航到发布页...")
            await page.goto(PUBLISH_URL, wait_until="domcontentloaded", timeout=45000)
            if foreground:
                await force_page_foreground(page, "xhs note publish page")
            try:
                await page.wait_for_load_state("load", timeout=10000)
            except Exception:
                logger.info("[Publisher] page load not fully idle, continuing after DOM ready")
            await asyncio.sleep(random.uniform(1, 2))

            if "login" in page.url:
                return {"success": False, "error": "登录态已过期，请重新登录"}

            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")

            # 1.5 切换到「图文」模式
            logger.info("[Publisher] 切换到图文模式...")
            await page.wait_for_selector('div.creator-tab, input[type="file"]', timeout=30000)

            os.makedirs(DEBUG_DIR, exist_ok=True)
            await page.screenshot(path=os.path.join(DEBUG_DIR, "debug_before_switch.png"), full_page=True)

            img_text_tab = page.locator(
                'xpath=//*[@id="web"]/div/div/div/div[1]/div[1]/div[5]'
            ).first
            try:
                await img_text_tab.wait_for(timeout=10000)
            except Exception:
                img_text_tab = page.get_by_text("\u4e0a\u4f20\u56fe\u6587", exact=True).first
                await img_text_tab.wait_for(timeout=5000)
            await img_text_tab.click()
            await asyncio.sleep(random.uniform(1.5, 2.5))
            try:
                await page.get_by_text("\u4e0a\u4f20\u56fe\u7247", exact=False).first.wait_for(timeout=10000)
            except Exception:
                await page.get_by_text("\u56fe\u7247", exact=False).first.wait_for(timeout=5000)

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
            await title_el.click()
            await asyncio.sleep(random.uniform(0.4, 0.8))
            await page.keyboard.type(title_text)
            await asyncio.sleep(random.uniform(0.6, 1.2))

            # 4. 填写正文
            logger.info("[Publisher] 填写正文...")
            body_sel = '.tiptap.ProseMirror,div.ql-editor,div[contenteditable="true"][class*="content"]'
            await page.wait_for_selector(body_sel, timeout=15000)
            body_el = await page.query_selector(body_sel)
            await body_el.click()
            await asyncio.sleep(random.uniform(0.4, 0.8))
            await page.keyboard.type(content)
            await asyncio.sleep(random.uniform(1, 1.5))

            # 5. 添加标签
            logger.info("[Publisher] 添加标签...")
            await _fill_tags(page, body_el, tags)
            await page.screenshot(path=os.path.join(DEBUG_DIR, "debug_after_tags.png"), full_page=True)

            # 5.5 滚动到底部
            logger.info("[Publisher] 滚动页面到底部...")
            await page.evaluate("""
                (() => {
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
                })();
            """)
            await asyncio.sleep(random.uniform(1.5, 2.5))

            # 5.6 关联商品
            if product_id or product_name:
                await _attach_product(page, product_id, product_name)

            # 6. 截图备份
            screenshot_path = os.path.join(DEBUG_DIR, f"preview_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
            await page.screenshot(path=screenshot_path, full_page=False)
            logger.info(f"[Publisher] 截图保存: {screenshot_path}")

            if dry_run or review_seconds > 0:
                if review_seconds > 0:
                    logger.info(f"[Publisher] 审查模式：停留 {review_seconds}s 供人工检查，不点击发布")
                    await asyncio.sleep(review_seconds)
                else:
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
            await asyncio.sleep(random.uniform(1, 1.5))
            await publish_btn.click()
            logger.info("[Publisher] 已点击发布按钮")

            # 8. 等待结果
            logger.info("[Publisher] 等待发布结果...")
            try:
                await page.wait_for_selector("text=发布成功", timeout=30000)
                logger.info("[Publisher] 发布成功")

                await asyncio.sleep(random.uniform(3, 5))
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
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
