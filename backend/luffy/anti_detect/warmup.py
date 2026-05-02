"""
会话暖机 — 发布前模拟真实用户浏览行为。

在导航到发布页之前，逛首页 → 看笔记 → 进创作者中心。
建立自然的 Referer 链和会话历史，减少触发风控的概率。
移植自 xhs-automation/note/publish/warmup-browser.js。
"""

import asyncio
import logging
import random

from playwright.async_api import Page

try:
    from luffy.anti_detect.human_input import (
        human_scroll, human_click, human_browse_behavior, random_delay, rand_int,
    )
except ImportError:
    from anti_detect.human_input import (
        human_scroll, human_click, human_browse_behavior, random_delay, rand_int,
    )

logger = logging.getLogger("anti_detect.warmup")


async def warmup_session(page: Page, duration: str = "short"):
    """执行暖机浏览。duration: 'short'(60-90s) 或 'long'(2-5min)。"""
    start_time = asyncio.get_event_loop().time()
    logger.info(f"[Warmup] 开始暖机浏览 ({duration})...")

    try:
        # Step 1: 访问小红书首页
        await page.goto("https://www.xiaohongshu.com/explore", wait_until="networkidle", timeout=25000)

        has_content = await page.wait_for_selector(
            'section.note-item, a[href*="/search_result/"], div[class*="note-item"], '
            'img[src*="xhscdn"], a[href*="/explore/"]',
            timeout=8000,
        ).then(lambda _: True).catch(lambda _: False)

        await asyncio.sleep(random.uniform(3, 5))

        if has_content:
            # 正常浏览笔记
            scroll_count = rand_int(3, 5)
            for i in range(scroll_count):
                await human_scroll(page, rand_int(300, 800) * (i + 1))
                await asyncio.sleep(random.uniform(2, 5))

            # 点击笔记卡片
            note_count = rand_int(2, 4) if duration == "long" else rand_int(1, 2)
            for _ in range(note_count):
                await human_scroll(page, rand_int(300, 700))
                await asyncio.sleep(random.uniform(1.5, 3))
                cards = await page.query_selector_all(
                    'a[href*="/explore/"], a[href*="/search_result/"], section.note-item a, a.cover'
                )
                if not cards:
                    break
                idx = random.randint(0, min(len(cards) - 1, 5))
                try:
                    await human_click(page, cards[idx])
                    await asyncio.sleep(random.uniform(5, 10))
                    await human_scroll(page, rand_int(300, 600))
                    await asyncio.sleep(random.uniform(3, 6))
                    await page.go_back(timeout=10000)
                    await asyncio.sleep(random.uniform(2, 4))
                except Exception:
                    break
        else:
            # 首页无内容 → 浏览搜索页
            logger.info("[Warmup] 首页未加载内容，改为浏览搜索页")
            topics = ["春季穿搭", "连衣裙", "小个子穿搭", "法式风格", "时尚好物"]
            topic = random.choice(topics)
            await page.goto(
                f"https://www.xiaohongshu.com/search_result?keyword={topic}",
                wait_until="networkidle", timeout=20000,
            )
            await asyncio.sleep(random.uniform(4, 7))
            scroll_count = rand_int(3, 5)
            for i in range(scroll_count):
                await human_scroll(page, rand_int(300, 700) * (i + 1))
                await asyncio.sleep(random.uniform(2, 5))

        # Long 模式额外浏览
        if duration == "long":
            try:
                for _ in range(rand_int(2, 4)):
                    await human_scroll(page, rand_int(500, 1200))
                    await asyncio.sleep(random.uniform(3, 7))
            except Exception:
                pass

        # 导航到创作者中心
        await page.goto("https://creator.xiaohongshu.com", wait_until="networkidle", timeout=20000)
        await asyncio.sleep(random.uniform(4, 8))

        await human_browse_behavior(page)
        await asyncio.sleep(random.uniform(2, 4))

        elapsed = int(asyncio.get_event_loop().time() - start_time)
        logger.info(f"[Warmup] 暖机完成 ({elapsed}s)")

    except Exception as e:
        elapsed = int(asyncio.get_event_loop().time() - start_time)
        logger.warning(f"[Warmup] 暖机中断 ({elapsed}s): {e}，继续发布")
