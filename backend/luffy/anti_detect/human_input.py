"""
人类行为模拟 — 逐字符打字、Bezier 曲线鼠标移动、随机滚动。

替代 CDP Input.insertText 的瞬间粘贴行为，避免触发反自动化检测。
移植自 xhs-automation/note/publish/human-input.js。
"""

import asyncio
import math
import random

from playwright.async_api import Page


def rand(min_val: float, max_val: float) -> float:
    return min_val + random.random() * (max_val - min_val)


def rand_int(min_val: int, max_val: int) -> int:
    return random.randint(min_val, max_val)


async def random_delay(min_ms: int = 300, max_ms: int = 1500):
    """随机等待（毫秒）。"""
    await asyncio.sleep(rand(min_ms, max_ms) / 1000)


# ── Bezier 曲线鼠标移动 ─────────────────────────────────────────────────────

def _bezier_point(t: float, p0: float, p1: float, p2: float, p3: float) -> float:
    u = 1 - t
    return u * u * u * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t * t * t * p3


async def human_mouse_move(page: Page, element):
    """模拟人类鼠标移动：从当前位置通过 Bezier 曲线移动到目标元素。"""
    box = await element.bounding_box()
    if not box:
        return

    target_x = box["x"] + box["width"] * rand(0.3, 0.7)
    target_y = box["y"] + box["height"] * rand(0.3, 0.7)

    start_x = rand(target_x - 200, target_x + 200)
    start_y = rand(target_y - 150, target_y + 150)

    cp1x = start_x + (target_x - start_x) * rand(0.2, 0.5) + rand(-50, 50)
    cp1y = start_y + (target_y - start_y) * rand(0.1, 0.3) + rand(-30, 30)
    cp2x = start_x + (target_x - start_x) * rand(0.5, 0.8) + rand(-30, 30)
    cp2y = start_y + (target_y - start_y) * rand(0.7, 0.9) + rand(-20, 20)

    steps = rand_int(10, 25)
    for i in range(steps + 1):
        t = i / steps
        # 加速-减速曲线
        eased = 2 * t * t if t < 0.5 else -1 + (4 - 2 * t) * t
        x = _bezier_point(eased, start_x, cp1x, cp2x, target_x)
        y = _bezier_point(eased, start_y, cp1y, cp2y, target_y)
        await page.mouse.move(x, y)
        await asyncio.sleep(rand(0.005, 0.02))


async def human_click(page: Page, target):
    """人类式点击：Bezier 移动 → 停顿 → 点击元素内随机位置。"""
    el = target
    if isinstance(target, str):
        el = await page.query_selector(target)
    if not el:
        raise ValueError(f"human_click: 找不到元素")

    await human_mouse_move(page, el)
    await asyncio.sleep(rand(0.05, 0.2))

    box = await el.bounding_box()
    if box:
        click_x = box["x"] + box["width"] * rand(0.35, 0.65)
        click_y = box["y"] + box["height"] * rand(0.35, 0.65)
        await page.mouse.click(click_x, click_y, delay=rand_int(30, 80))
    else:
        await el.click()


# ── 逐字符打字 ───────────────────────────────────────────────────────────────

async def human_type(page: Page, text: str, min_delay: int = 50, max_delay: int = 150):
    """模拟人类打字：通过 CDP Input.insertText 逐字符输入（支持中文/emoji）。

    复用外部 CDP session 以避免频繁创建。
    """
    cdp = await page.context.new_cdp_session(page)

    for char in text:
        if char == "\n":
            await page.keyboard.press("Enter")
            await asyncio.sleep(rand(0.2, 0.5))
            continue

        await cdp.send("Input.insertText", {"text": char})

        # 打字间隔：中文字符稍慢，标点稍快
        if "一" <= char <= "鿿":
            delay = rand(min_delay * 1.5, max_delay * 2) / 1000
        elif char in " ，。！？、；：""''（）":
            delay = rand(min_delay * 0.5, max_delay * 0.8) / 1000
        else:
            delay = rand(min_delay, max_delay) / 1000

        # 偶尔更长停顿（模拟思考）
        if random.random() < 0.05:
            delay += rand(0.3, 0.8)

        await asyncio.sleep(delay)

    await cdp.detach()


async def human_insert_text(page: Page, selector: str, text: str):
    """人类式文本输入：点击 → 全选清空 → 逐字符打字。"""
    el = await page.query_selector(selector)
    if not el:
        raise ValueError(f"human_insert_text: 找不到元素 {selector}")

    await human_click(page, el)
    await asyncio.sleep(rand(0.2, 0.4))

    await page.keyboard.press("Control+A")
    await asyncio.sleep(rand(0.1, 0.2))
    await page.keyboard.press("Backspace")
    await asyncio.sleep(rand(0.1, 0.3))

    await human_type(page, text)


# ── 随机滚动 ─────────────────────────────────────────────────────────────────

async def human_scroll(page: Page, target_y: int):
    """模拟人类滚动：渐进式缓动滚动（不是一步到位）。"""
    current_y = await page.evaluate("() => window.scrollY")
    distance = target_y - current_y
    steps = rand_int(5, 15)

    for i in range(steps):
        progress = (i + 1) / steps
        eased = 1 - (1 - progress) ** 3  # ease-out cubic
        scroll_to = current_y + distance * eased
        await page.evaluate(f"window.scrollTo(0, {scroll_to})")
        await asyncio.sleep(rand(0.03, 0.08))


async def human_browse_behavior(page: Page):
    """进入页面后的随机浏览行为：小幅滚动 1-3 次再滚回。"""
    scroll_count = rand_int(1, 3)
    total_scrolled = 0
    for _ in range(scroll_count):
        scroll_y = rand_int(100, 400)
        await page.mouse.wheel(0, scroll_y)
        total_scrolled += scroll_y
        await asyncio.sleep(rand(0.5, 1.2))

    if total_scrolled > 0:
        back_steps = rand_int(1, 3)
        per_step = math.ceil(total_scrolled / back_steps)
        for _ in range(back_steps):
            await page.mouse.wheel(0, -per_step - rand_int(-50, 50))
            await asyncio.sleep(rand(0.2, 0.5))
