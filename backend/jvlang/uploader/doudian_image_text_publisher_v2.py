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
    from jvlang.utils.browser import force_page_foreground, open_isolated_task_context
    from jvlang.utils.logger import setup_logger
except ImportError:
    from utils.browser import force_page_foreground, open_isolated_task_context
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
DEFAULT_MUSIC_KEYWORD = ""
CHILDRENSWEAR_MUSIC_KEYWORDS = [
    "童装爆款BGM",
    "童装带货BGM",
    "童装展示BGM",
    "童装上新BGM",
    "童装穿搭BGM",
    "儿童穿搭BGM",
    "萌娃穿搭BGM",
    "亲子穿搭BGM",
    "童装卡点BGM",
    "穿搭卡点BGM",
    "童装走秀BGM",
    "童装模特BGM",
    "童装商品展示",
    "童装挂车",
    "童装橱窗",
    "童装电商",
    "童装种草",
    "童装好物",
    "童装推荐",
    "童装上身",
    "童装试穿",
    "童装实拍",
    "童装细节展示",
    "童装爆款",
    "童装穿搭",
    "童装带货",
    "童装展示",
    "爆款童装",
    "儿童服装",
    "儿童衣服",
    "童装套装",
    "儿童套装",
    "女童套装",
    "男童套装",
    "女童连衣裙",
    "男童T恤",
    "儿童T恤",
    "儿童短裤",
    "儿童防晒衣",
    "儿童牛仔裤",
    "儿童运动套装",
    "宝宝套装",
    "萌娃穿搭",
    "儿童穿搭",
    "亲子穿搭",
    "宝宝穿搭",
    "女童穿搭",
    "男童穿搭",
    "夏日童装",
    "夏季童装",
    "夏日穿搭",
    "夏季穿搭",
    "夏日清爽",
    "夏日元气",
    "清爽童装",
    "春夏童装",
    "秋季童装",
    "秋冬童装",
    "换季穿搭",
    "童装上新",
    "幼儿园穿搭",
    "开学穿搭",
    "开学季穿搭",
    "校园穿搭",
    "放学穿搭",
    "周末出游",
    "亲子出游",
    "儿童出游",
    "海边穿搭",
    "旅行穿搭",
    "户外穿搭",
    "运动穿搭",
    "休闲穿搭",
    "日常穿搭",
    "六一儿童节",
    "儿童节快乐",
    "宝贝出街",
    "萌娃出街",
    "童趣",
    "萌娃",
    "可爱宝宝",
    "元气宝宝",
    "阳光少年",
    "甜美女童",
    "活力男童",
    "童真",
    "童年",
    "快乐宝贝",
    "宝贝成长",
    "小朋友",
    "可爱日常",
    "清新日常",
    "治愈日常",
    "元气日常",
    "甜美日常",
    "活力日常",
    "宝宝日常",
    "萌娃日常",
    "童装日常",
    "轻快节奏",
    "轻快BGM",
    "欢快BGM",
    "可爱BGM",
    "治愈BGM",
    "清新BGM",
    "元气BGM",
    "活力BGM",
    "甜美BGM",
    "俏皮BGM",
    "童趣BGM",
    "亲子BGM",
    "萌娃BGM",
    "宝宝BGM",
    "小朋友BGM",
    "儿童BGM",
    "快乐BGM",
    "阳光BGM",
    "轻松BGM",
    "干净BGM",
    "活力卡点",
    "可爱卡点",
    "童装卡点",
    "清新卡点",
    "甜美卡点",
    "萌娃卡点",
    "亲子卡点",
    "日常卡点",
    "上新卡点",
    "商品卡点",
    "带货卡点",
    "节奏卡点",
    "轻快卡点",
    "亲子日常",
    "模特穿搭",
    "儿童模特",
    "童模走秀",
    "小模特",
    "萌娃走秀",
    "儿童走秀",
    "穿搭走秀",
    "商品走秀",
    "可爱童声",
    "甜甜童趣",
    "轻盈质感片段",
    "温柔质感",
    "清新质感",
    "高级童装",
    "干净清爽",
    "轻盈夏日",
    "活力童装",
    "甜美童装",
    "可爱童装",
    "元气童装",
    "治愈童装",
    "亲子童装",
    "校园童装",
    "小美好",
    "快乐小孩",
    "阳光正好",
    "夏天的风",
    "元气满满",
    "可爱进行曲",
    "治愈系",
    "轻松愉快",
    "活泼可爱",
    "可爱轻音乐",
    "欢快轻音乐",
    "儿童轻音乐",
    "治愈轻音乐",
    "清新轻音乐",
    "可爱纯音乐",
    "欢快纯音乐",
    "儿童纯音乐",
    "治愈纯音乐",
    "清新纯音乐",
    "抖音热歌",
    "抖音热门BGM",
    "热门卡点",
    "热门带货",
    "爆款带货",
    "电商带货",
    "带货音乐",
    "商品展示音乐",
    "穿搭音乐",
    "童装音乐",
    "可爱音乐",
    "元气音乐",
    "亲子音乐",
    "萌娃音乐",
]

# 2026-06-02: 抖店图文挂车抽屉的新流程。绝对 XPath 会随 body 下弹窗容器变化，
# 这里只作为兜底；主流程优先使用可见文本/角色定位。
LINK_CARD_XPATH = (
    "xpath=/html/body/div[6]/div/div[2]/div/div/div[2]/div/div/div/div/"
    "div[1]/div[2]/div[2]/div/div/div/div/div/div[1]"
)
PRODUCT_PICKER_BUTTON_XPATH = (
    "xpath=/html/body/div[6]/div/div[2]/div/div/div[2]/div/div/div/div/"
    "div[1]/div[2]/div[3]/div[3]/div/div/div/div/button"
)
PRODUCT_ID_INPUT_XPATH = (
    "xpath=/html/body/div[7]/div/div/div/div/div[2]/div/div[1]/div[2]/div/form/"
    "div[1]/div[2]/div/div/div/div/div/div/div[2]/span/span/input"
)
PRODUCT_QUERY_BUTTON_XPATH = (
    "xpath=/html/body/div[7]/div/div/div/div/div[2]/div/div[1]/div[2]/div/form/"
    "div[3]/button[1]"
)
PRODUCT_RADIO_XPATH = (
    "xpath=/html/body/div[7]/div/div/div/div/div[2]/div/div[1]/div[3]/div/"
    "div/div/label/span[1]/input"
)
PRODUCT_CONFIRM_BUTTON_XPATH = (
    "xpath=/html/body/div[7]/div/div/div/div/div[3]/div/div[2]/button[1]"
)
IMAGE_UPLOAD_TARGET_XPATH = (
    "xpath=/html/body/div[6]/div/div[2]/div/div/div[2]/div/div/div/div/"
    "div[1]/div[2]/div[4]/div[3]/div/div/div/div[2]/ul/div[1]/div/label/div"
)


def _pick_music_keyword(keyword: str = "") -> str:
    keyword = (keyword or "").strip()
    if keyword:
        return keyword
    return random.choice(CHILDRENSWEAR_MUSIC_KEYWORDS)


async def _close_browser_context(ctx, browser) -> None:
    try:
        await ctx.close()
    except Exception as e:
        logger.warning(f"[抖店v2] 关闭浏览器上下文失败: {e}")
    try:
        await browser.close()
    except Exception as e:
        logger.warning(f"[抖店v2] 关闭浏览器失败: {e}")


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


async def _click_first_visible(page: Page, selectors: list[str], label: str, timeout: int = 4000, force: bool = False) -> bool:
    """Click the first visible selector candidate."""
    for sel in selectors:
        try:
            el = page.locator(sel).first
            await el.wait_for(state="visible", timeout=timeout)
            await el.click(force=force)
            await asyncio.sleep(0.8)
            logger.info(f"[抖店v2] 已点击{label} via {sel}")
            return True
        except Exception:
            continue
    return False


async def _select_link_card(page: Page) -> bool:
    """选择「挂车图文」卡片，等待小黄车商品入口出现。"""
    try:
        cards = page.locator(CARD_WRAPPER)
        count = await cards.count()
        for i in range(count):
            card = cards.nth(i)
            text = (await card.text_content() or "").strip()
            if "挂车图文" not in text or "非挂车" in text:
                continue
            cls = (await card.get_attribute("class") or "")
            if "cardSelected" in cls or "selected" in cls.lower():
                logger.info("[抖店v2] 挂车图文 已选中")
            else:
                await card.click()
                logger.info("[抖店v2] 已选择挂车图文")
            await asyncio.sleep(1)
            return True
    except Exception as e:
        logger.warning(f"[抖店v2] 选择挂车卡片异常: {e}")

    for action in [
        lambda: page.get_by_text("挂车图文", exact=True).click(),
        lambda: page.locator(LINK_CARD_XPATH).first.click(force=True),
    ]:
        try:
            await action()
            await asyncio.sleep(1)
            logger.info("[抖店v2] 已选择挂车图文(兜底)")
            return True
        except Exception:
            continue
    return False


async def _set_product_with_picker(page: Page, product_id: str) -> bool:
    """新图文挂车流程: 挂车图文 -> 选择商品 -> 按商品编号查询 -> 单选 -> 确定。"""
    product_id = (product_id or "").strip()
    if not product_id:
        logger.warning("[抖店v2] product_id 为空，无法挂车")
        return False

    logger.info(f"[抖店v2] 挂车选择商品: {product_id}")
    if not await _select_link_card(page):
        logger.warning("[抖店v2] 未能选择挂车图文")
        return False

    # 已经挂上同一个商品时直接复用。
    try:
        if await page.locator(f"text={product_id}").count() > 0:
            logger.info(f"[抖店v2] 商品已在抽屉中: {product_id}")
            return True
    except Exception:
        pass

    opened = await _click_first_visible(
        page,
        [
            PRODUCT_PICKER_BUTTON_XPATH,
            f'{DRAWER_BODY} button:has-text("选择商品")',
            f'{DRAWER_BODY} button:has-text("更换")',
            'button:has-text("选择商品")',
            'button:has-text("更换")',
        ],
        "选择商品按钮",
        timeout=6000,
    )
    if not opened:
        logger.warning("[抖店v2] 未找到选择商品按钮")
        return False

    try:
        await page.get_by_text("商品编号", exact=True).wait_for(state="visible", timeout=8000)
    except Exception:
        logger.warning("[抖店v2] 商品选择弹窗未出现")
        return False

    # 当前弹窗有两个 placeholder=请输入 的文本框：商品名称、商品编号。
    # 商品 ID 必须填右侧「商品编号」框，避免把 ID 填进商品名称导致查询不准。
    input_filled = False
    for action in [
        lambda: page.locator('input[placeholder="请输入"]').nth(1).fill(product_id),
        lambda: page.locator(PRODUCT_ID_INPUT_XPATH).first.fill(product_id),
    ]:
        try:
            await action()
            input_filled = True
            break
        except Exception:
            continue
    if not input_filled:
        logger.warning("[抖店v2] 未找到商品编号输入框")
        return False

    await asyncio.sleep(0.3)
    queried = await _click_first_visible(
        page,
        [
            PRODUCT_QUERY_BUTTON_XPATH,
            'button:has-text("查询")',
        ],
        "商品查询按钮",
        timeout=5000,
    )
    if not queried:
        logger.warning("[抖店v2] 未找到查询按钮")
        return False

    await asyncio.sleep(1.5)
    try:
        await page.locator(f"text={product_id}").first.wait_for(state="visible", timeout=5000)
    except Exception:
        logger.warning(f"[抖店v2] 查询后未看到商品ID: {product_id}")
        return False

    checked = False
    for action in [
        lambda: page.get_by_role("radio", name=re.compile(re.escape(product_id))).check(force=True),
        lambda: page.locator(f'xpath=//label[contains(., "{product_id}")]//input[@type="radio"]').first.check(force=True),
        lambda: page.locator(PRODUCT_RADIO_XPATH).first.check(force=True),
    ]:
        try:
            await action()
            checked = True
            break
        except Exception:
            continue
    if not checked:
        logger.warning(f"[抖店v2] 未找到商品单选项: {product_id}")
        return False

    await asyncio.sleep(0.5)
    confirmed = await _click_first_visible(
        page,
        [
            PRODUCT_CONFIRM_BUTTON_XPATH,
            'button:has-text("确定")',
        ],
        "商品确定按钮",
        timeout=5000,
    )
    if not confirmed:
        logger.warning("[抖店v2] 商品弹窗确定失败")
        return False

    await asyncio.sleep(2)
    try:
        if await page.locator(f"text={product_id}").count() > 0:
            logger.info(f"[抖店v2] 商品已挂车: {product_id}")
            return True
    except Exception:
        pass

    logger.warning(f"[抖店v2] 确定后未在抽屉中看到商品ID: {product_id}")
    return False


async def _get_cart_title_value(page: Page) -> str:
    """Read generated cart title from the Doudian drawer."""
    for sel in [
        f'{DRAWER_BODY} input[placeholder="请输入小黄车标题"]',
        'input[placeholder="请输入小黄车标题"]',
    ]:
        try:
            inputs = page.locator(sel)
            count = await inputs.count()
            for idx in range(count):
                el = inputs.nth(idx)
                if await el.is_visible():
                    return (await el.input_value(timeout=1000) or "").strip()
        except Exception:
            continue
    return ""


async def _click_cart_title_refresh(page: Page) -> bool:
    """Click the cart-title "换一换" action."""
    try:
        clicked = await page.evaluate("""(drawerSelector) => {
            const visible = (el) => {
                const r = el.getBoundingClientRect();
                const style = window.getComputedStyle(el);
                return r.width > 0 && r.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
            };
            const root = document.querySelector(drawerSelector) || document;
            const containers = Array.from(root.querySelectorAll('[class*="container"], div'))
                .filter((el) => visible(el) && (el.innerText || el.textContent || '').includes('已为你生成小黄车标题'));
            for (const container of containers.reverse()) {
                const refreshText = Array.from(container.querySelectorAll('*')).find((el) => {
                    const text = (el.innerText || el.textContent || '').trim();
                    return visible(el) && text === '换一换';
                });
                if (!refreshText) continue;
                const clickable = refreshText.closest('[class*="acitonWrapper"],[class*="actionWrapper"],button,a,[role="button"]') || refreshText.parentElement || refreshText;
                clickable.click();
                return true;
            }
            return false;
        }""", DRAWER_BODY)
        if clicked:
            logger.info("[抖店v2] 已点击小黄车标题换一换(JS兜底)")
            return True
    except Exception as e:
        logger.warning(f"[抖店v2] 小黄车标题换一换 JS 点击失败: {e}")
    return False


async def _ensure_cart_title_generated(page: Page, max_attempts: int = 3) -> bool:
    """Ensure Doudian generated a non-empty cart title before publish."""
    try:
        await page.locator('input[placeholder="请输入小黄车标题"]').first.wait_for(state="attached", timeout=8000)
    except Exception:
        logger.warning("[抖店v2] 未找到小黄车标题输入框")
        return False

    for attempt in range(max_attempts + 1):
        value = await _get_cart_title_value(page)
        if value:
            logger.info(f"[抖店v2] 小黄车标题已生成: {value}")
            return True

        if attempt >= max_attempts:
            break

        logger.info(f"[抖店v2] 小黄车标题为空，尝试换一换({attempt + 1}/{max_attempts})")
        if not await _click_cart_title_refresh(page):
            logger.warning("[抖店v2] 未找到小黄车标题换一换按钮")
            return False

        saw_generating = False
        for _ in range(40):
            await asyncio.sleep(1)
            value = await _get_cart_title_value(page)
            if value:
                logger.info(f"[抖店v2] 小黄车标题已生成: {value}")
                return True
            try:
                generating = page.locator('text=AI正在为你生成')
                generating_count = await generating.count()
                generating_visible = False
                for idx in range(generating_count):
                    if await generating.nth(idx).is_visible():
                        generating_visible = True
                        break
                saw_generating = saw_generating or generating_visible
                if saw_generating and not generating_visible:
                    await asyncio.sleep(3)
                    value = await _get_cart_title_value(page)
                    if value:
                        logger.info(f"[抖店v2] 小黄车标题已生成: {value}")
                        return True
                    break
            except Exception:
                pass

    logger.warning("[抖店v2] 小黄车标题生成失败，输入框仍为空")
    return False


async def _select_ai_generated_declaration(page: Page) -> bool:
    """Select the new Doudian self-declaration option: content generated by AI."""
    logger.info("[抖店v2] 检查自主声明...")

    try:
        open_state = await page.evaluate("""(drawerSelector) => {
            const visible = (el) => {
                const r = el.getBoundingClientRect();
                const style = window.getComputedStyle(el);
                return r.width > 0 && r.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
            };
            const root = document.querySelector(drawerSelector) || document;
            const blocks = Array.from(root.querySelectorAll('[class*="container"], div'))
                .filter((el) => visible(el) && (el.innerText || el.textContent || '').includes('自主声明'));
            for (const block of blocks) {
                const text = block.innerText || block.textContent || '';
                if (text.includes('内容由AI生成')) return 'already';
                const trigger = Array.from(block.querySelectorAll('[class*="trigger"], button, [role="button"]'))
                    .find((el) => {
                        const t = (el.innerText || el.textContent || '').trim();
                        return visible(el) && (t.includes('无需添加自主声明') || t.includes('内容由AI生成'));
                    });
                const textNode = Array.from(block.querySelectorAll('*')).find((el) => {
                    const t = (el.innerText || el.textContent || '').trim();
                    return visible(el) && (t === '无需添加自主声明' || t === '内容由AI生成');
                });
                const clickable = trigger || textNode?.closest('[class*="trigger"], button, [role="button"]') || textNode;
                if (!clickable) continue;
                clickable.click();
                return 'clicked';
            }
            return 'absent';
        }""", DRAWER_BODY)
    except Exception as e:
        logger.warning(f"[抖店v2] 自主声明检查异常: {e}")
        return True

    if open_state == "absent":
        logger.info("[抖店v2] 页面未出现自主声明，跳过")
        return True
    if open_state == "already":
        logger.info("[抖店v2] 自主声明已是「内容由AI生成」")
        return True
    if open_state != "clicked":
        logger.warning("[抖店v2] 未能打开自主声明弹窗")
        return False

    try:
        modal = page.locator('.auxo-modal-content:has-text("作者自主声明")').last
        await modal.wait_for(state="visible", timeout=6000)
    except Exception:
        logger.warning("[抖店v2] 自主声明弹窗未出现")
        return False

    selected = False
    for action in [
        lambda: page.locator('.auxo-modal-content:has-text("作者自主声明") input[value="aigc"]').last.check(force=True),
        lambda: page.locator('.auxo-modal-content:has-text("作者自主声明") label:has-text("内容由AI生成")').last.click(force=True),
        lambda: page.get_by_text("内容由AI生成", exact=True).last.click(force=True),
    ]:
        try:
            await action()
            selected = True
            break
        except Exception:
            continue
    if not selected:
        try:
            selected = bool(await page.evaluate("""() => {
                const visible = (el) => {
                    const r = el.getBoundingClientRect();
                    const style = window.getComputedStyle(el);
                    return r.width > 0 && r.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
                };
                const modals = Array.from(document.querySelectorAll('.auxo-modal-content'))
                    .filter((el) => visible(el) && (el.innerText || el.textContent || '').includes('作者自主声明'));
                const modal = modals[modals.length - 1];
                if (!modal) return false;
                const input = modal.querySelector('input[value="aigc"]');
                const label = input?.closest('label') || Array.from(modal.querySelectorAll('label, [role="radio"], div, span'))
                    .find((el) => visible(el) && (el.innerText || el.textContent || '').trim().includes('内容由AI生成'));
                if (!label) return false;
                label.click();
                return true;
            }"""))
            if selected:
                logger.info("[抖店v2] 已选择「内容由AI生成」(JS兜底)")
        except Exception as e:
            logger.warning(f"[抖店v2] 自主声明 JS 选择失败: {e}")
    if not selected:
        logger.warning("[抖店v2] 未找到「内容由AI生成」选项")
        return False

    await asyncio.sleep(0.5)
    confirmed = False
    for sel in [
        '.auxo-modal-content:has-text("作者自主声明") .auxo-modal-footer button.auxo-btn-primary:has-text("确定")',
        '.auxo-modal-content:has-text("作者自主声明") button.auxo-btn-primary:has-text("确定")',
        '.auxo-modal-footer button.auxo-btn-primary:has-text("确定")',
    ]:
        try:
            btn = page.locator(sel).last
            await btn.wait_for(state="visible", timeout=3000)
            await btn.click()
            confirmed = True
            break
        except Exception:
            continue
    if not confirmed:
        logger.warning("[抖店v2] 自主声明确定按钮点击失败")
        return False

    await asyncio.sleep(1)
    try:
        ok = await page.evaluate("""(drawerSelector) => {
            const root = document.querySelector(drawerSelector) || document;
            const blocks = Array.from(root.querySelectorAll('[class*="container"], div'))
                .filter((el) => (el.innerText || el.textContent || '').includes('自主声明'));
            return blocks.some((el) => (el.innerText || el.textContent || '').includes('内容由AI生成'));
        }""", DRAWER_BODY)
        if not ok:
            logger.warning("[抖店v2] 自主声明确认后未显示「内容由AI生成」")
            return False
    except Exception as e:
        logger.warning(f"[抖店v2] 自主声明确认结果检查异常: {e}")

    logger.info("[抖店v2] 自主声明已选择「内容由AI生成」")
    return True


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
                for upload_sel in [
                    IMAGE_UPLOAD_TARGET_XPATH,
                    f'{DRAWER_BODY} [class*="batchImageUpload"]',
                    '[class*="batchImageUpload"]',
                ]:
                    try:
                        async with page.expect_file_chooser() as fc_info:
                            await page.locator(upload_sel).first.click(timeout=3000)
                        fc = await fc_info.value
                        await fc.set_files(img)
                        break
                    except Exception:
                        continue
                else:
                    raise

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

        # 选完商品后抖店会自动生成正文。对 Slate 根 contenteditable 直接 fill
        # 比键盘 Control+A 更稳定，能一次性替换平台模板内容。
        try:
            await ed.fill(content)
            await asyncio.sleep(0.5)
            actual = (await ed.inner_text(timeout=1000) or "").strip()
            if actual:
                logger.info(f"[抖店v2] 正文已直接替换 ({len(content)}字)")
                return
        except Exception as fill_e:
            logger.warning(f"[抖店v2] 直接替换正文失败，改用键盘输入: {fill_e}")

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
    keyword = _pick_music_keyword(keyword)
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

    async def _music_attached_to_form() -> bool:
        try:
            await _scroll_drawer_bottom()
            return bool(await page.evaluate("""(drawerSelector) => {
                const visible = (el) => {
                    const r = el.getBoundingClientRect();
                    const style = window.getComputedStyle(el);
                    return r.width > 0 && r.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
                };
                const body = document.querySelector(drawerSelector);
                if (!body) return false;
                const text = body.innerText || body.textContent || '';
                const addButtons = Array.from(body.querySelectorAll('button'))
                    .filter((el) => visible(el) && (el.innerText || el.textContent || '').includes('添加音乐'));
                if (addButtons.length === 0) return true;
                return /更换音乐|删除音乐|已选择音乐|已添加音乐|音乐名称/.test(text);
            }""", DRAWER_BODY))
        except Exception:
            return False

    async def _confirm_music_selection() -> bool:
        for sel in [
            '.auxo-drawer-right .auxo-drawer-footer button.auxo-btn-primary:has-text("确定")',
            '.auxo-drawer-open .auxo-drawer-footer button.auxo-btn-primary:has-text("确定")',
            '.auxo-modal button.auxo-btn-primary:has-text("确定")',
            '.auxo-modal button:has-text("确定")',
            'button.auxo-btn-primary:has-text("确定")',
        ]:
            try:
                btn = page.locator(sel).last
                await btn.wait_for(state="visible", timeout=3000)
                await btn.click()
                await asyncio.sleep(1.5)
                logger.info(f"[抖店v2] 已确认音乐选择 via {sel}")
                if await _music_attached_to_form():
                    return True
                logger.warning("[抖店v2] 已点击音乐确定，但表单中仍未看到已添加音乐")
                return False
            except Exception:
                continue
        logger.warning("[抖店v2] 已点音乐结果，但未找到音乐确认按钮")
        return False

    async def _click_first_music_result() -> bool:
        result_selectors = [
            '.auxo-drawer-right [role="list"] [role="button"]',
            '.auxo-drawer-open [role="list"] [role="button"]',
            '.auxo-drawer-right [class*="list"] [role="button"]',
            '.auxo-drawer-open [class*="list"] [role="button"]',
            '.auxo-modal [class*="musicList"] [class*="item"]',
            '.auxo-modal [class*="MusicList"] [class*="item"]',
            '.auxo-modal [class*="songList"] [class*="item"]',
            '.auxo-modal [class*="SongList"] [class*="item"]',
            '.auxo-modal [class*="audioList"] [class*="item"]',
            '.auxo-modal [class*="AudioList"] [class*="item"]',
            '.auxo-modal [class*="musicItem"]',
            '.auxo-modal [class*="MusicItem"]',
            '.auxo-modal [class*="songItem"]',
            '.auxo-modal [class*="SongItem"]',
            '.auxo-modal [role="listitem"]',
            '.auxo-modal li',
            '.auxo-modal tbody tr',
            '.auxo-popover [class*="musicList"] [class*="item"]',
            '.auxo-popover [class*="musicItem"]',
            '.auxo-popover [role="listitem"]',
        ]
        skip_words = ("搜索", "取消", "确定", "添加音乐", "选择音乐", "更多", "发布图文")
        for sel in result_selectors:
            try:
                items = page.locator(sel)
                count = await items.count()
                for i in range(count):
                    item = items.nth(i)
                    if not await item.is_visible():
                        continue
                    text = (await item.text_content() or "").strip()
                    if not text or any(word in text for word in skip_words):
                        continue
                    await item.scroll_into_view_if_needed()
                    await item.click()
                    await asyncio.sleep(1)
                    logger.info(f"[抖店v2] 已点击第一个音乐结果 via {sel}: {text[:40]}")
                    return True
            except Exception:
                continue

        try:
            clicked = await page.evaluate("""(skipWords) => {
                const visible = (el) => {
                    const r = el.getBoundingClientRect();
                    const style = window.getComputedStyle(el);
                    return r.width > 30 && r.height > 20 && style.visibility !== 'hidden' && style.display !== 'none';
                };
                const roots = Array.from(document.querySelectorAll('.auxo-drawer-right, .auxo-drawer-open, .auxo-modal, .auxo-popover'))
                    .filter(visible);
                for (const root of roots.reverse()) {
                    const nodes = Array.from(root.querySelectorAll(
                        '[class*="music"],[class*="Music"],[class*="song"],[class*="Song"],[class*="audio"],[class*="Audio"],[role="listitem"],li,tr'
                    ));
                    const item = nodes.find((el) => {
                        if (!visible(el)) return false;
                        const r = el.getBoundingClientRect();
                        if (r.height > 180 || r.width < 120) return false;
                        const text = (el.innerText || el.textContent || '').trim();
                        if (text.length < 2 || text.length > 220) return false;
                        return !skipWords.some((word) => text.includes(word));
                    });
                    if (item) {
                        item.scrollIntoView({block: 'center', inline: 'center'});
                        item.click();
                        return true;
                    }
                }
                return false;
            }""", list(skip_words))
            if clicked:
                await asyncio.sleep(1)
                logger.info("[抖店v2] 已点击第一个音乐结果(JS兜底)")
                return True
        except Exception as e:
            logger.warning(f"[抖店v2] 点击第一个音乐结果 JS 失败: {e}")
        return False

    # 4. 搜索完成后必须明确点击第一个音乐结果，再点击确定。
    if await _click_first_music_result():
        return await _confirm_music_selection()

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
        browser, ctx = await open_isolated_task_context(
            p,
            channel="msedge",
            state_file=state,
            foreground=foreground,
            no_viewport=True,
        )
        page = await ctx.new_page()
        if foreground:
            await force_page_foreground(page, "doudian image_text v2 initial")

        try:
            # 1. 导航 → 进入内容管理
            if not await _navigate(page):
                await _close_browser_context(ctx, browser)
                return {"ok": False, "error": "找不到「图文运营」入口, 登录态可能已过期"}

            # 2. 打开发布抽屉
            if not await _open_drawer(page):
                await _close_browser_context(ctx, browser)
                return {"ok": False, "error": "找不到「发布图文」按钮"}

            # 3. 选择图文类型。挂车商品必须先选商品；抖店会自动生成作品描述
            # 和小黄车标题，本系统不再覆盖这些平台生成内容。
            if product_keyword:
                product_ok = await _set_product_with_picker(page, product_keyword)
                if not product_ok:
                    await _close_browser_context(ctx, browser)
                    return {"ok": False, "error": f"承接商品选择失败: {product_keyword}"}
            else:
                await _select_nolink_card(page)

            # 7. 选择音乐（发布必填）
            selected_music_keyword = _pick_music_keyword(music_keyword)
            logger.info(f"[抖店v2] 本次音乐搜索词: {selected_music_keyword}")
            music_ok = await _select_music(page, selected_music_keyword)
            if not music_ok:
                logger.warning("[抖店v2] 音乐未选择，发布可能被页面拦截")

            # 8. 新版抖店要求填写「自主声明」，AI 生成的图文统一选择「内容由AI生成」。
            if not await _select_ai_generated_declaration(page):
                await _close_browser_context(ctx, browser)
                return {"ok": False, "error": "自主声明选择失败，未点击发布"}

            # 5. 上传图片
            uploaded = await _upload_images(page, images)
            if uploaded == 0:
                await _close_browser_context(ctx, browser)
                return {"ok": False, "error": "所有图片上传失败"}

            # 6. 填标题/正文
            # 挂车图文选商品后，抖店会自动生成作品描述和小黄车标题；
            # 使用平台自动生成内容，避免本系统文案覆盖或残留混入。
            if product_keyword:
                logger.info("[抖店v2] 挂车图文使用抖店自动生成的作品描述和小黄车标题")
            else:
                if title:
                    await _fill_title(page, title)
                if content:
                    await _fill_body(page, content)

            if product_keyword and not await _ensure_cart_title_generated(page, max_attempts=3):
                await _close_browser_context(ctx, browser)
                return {"ok": False, "error": "发布前检查失败: 小黄车标题为空"}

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
                    await _close_browser_context(ctx, browser)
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
                await _close_browser_context(ctx, browser)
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
            await _close_browser_context(ctx, browser)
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
