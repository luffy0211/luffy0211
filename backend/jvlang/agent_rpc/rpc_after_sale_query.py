"""Agent RPC: rpc_after_sale_query"""
import asyncio
import logging
import time

logger = logging.getLogger("agent.rpc_after_sale_query")

async def rpc_after_sale_query(params: dict) -> dict:
    """抖店售后工作台 — 查询待商家收货的已发货订单，匹配关键字"""
    from playwright.async_api import async_playwright
    from agent_rpc.task_browser import force_page_foreground, open_isolated_task_context
    from config import get_state_file, BROWSER_CHANNEL

    HOMEPAGE_URL = "https://fxg.jinritemai.com/ffa/mshop/homepage/index"
    KEYWORDS = params.get("keywords") or ["惠馨", "王圣召", "王亚威"]
    account_name = params.get("account_name", "") or None
    state_file = get_state_file("doudian", account_name)
    foreground = params.get("browser_mode") != "hidden"

    matched: list[dict] = []
    rpc_t0 = time.perf_counter()

    playwright = None
    browser = None
    context = None
    try:
        playwright = await async_playwright().start()
        logger.info("[after-sale] 正在启动浏览器... browser_mode=%s foreground=%s", params.get("browser_mode", "foreground"), foreground)
        step_t0 = time.perf_counter()
        browser, context = await open_isolated_task_context(
            playwright,
            channel=BROWSER_CHANNEL,
            state_file=state_file,
            foreground=foreground,
            no_viewport=True,
        )
        logger.info(f"[after-sale][perf] browser_ready elapsed={time.perf_counter() - step_t0:.2f}s")
        try:
            page = await context.new_page()
            if foreground:
                await force_page_foreground(page, "after-sale initial")

            logger.info("[after-sale] 打开首页...")
            step_t0 = time.perf_counter()
            await page.goto(HOMEPAGE_URL, wait_until="domcontentloaded")
            await asyncio.sleep(3)
            if foreground:
                await force_page_foreground(page, "after-sale homepage")
            logger.info(f"[after-sale][perf] homepage_loaded elapsed={time.perf_counter() - step_t0:.2f}s")

            logger.info("[after-sale] 点击售后工作台...")
            step_t0 = time.perf_counter()
            after_sale = page.locator(
                'xpath=(//div[contains(@class,"titleContainer")]/a[text()="售后工作台"])[1]'
            )
            await after_sale.wait_for(state="visible", timeout=15000)
            await after_sale.click()
            await asyncio.sleep(3)
            if foreground:
                await force_page_foreground(page, "after-sale workspace")
            if page.is_closed():
                raise RuntimeError("抖店售后页面在筛选前被关闭")
            logger.info(f"[after-sale][perf] after_sale_opened elapsed={time.perf_counter() - step_t0:.2f}s")

            # 点击「退货待商家收货」筛选标签（等待页面加载，多试几次）
            logger.info("[after-sale] 点击退货待商家收货...")
            step_t0 = time.perf_counter()
            clicked = False
            for retry in range(10):
                target = page.locator(
                    'xpath=//div[contains(@class,"item__")]//span[text()="退货待商家收货"]'
                ).first
                if await target.count() > 0 and await target.is_visible(timeout=3000):
                    await target.click()
                    clicked = True
                    break
                target = page.locator(
                    'xpath=(//span[contains(@class,"label-") and text()="退货待收货"])[1]'
                )
                if await target.count() > 0 and await target.is_visible(timeout=3000):
                    await target.click()
                    clicked = True
                    break
                logger.info(f"[after-sale] 标签未加载，等待重试 {retry+1}/10...")
                await asyncio.sleep(2)
            if not clicked:
                logger.warning("[after-sale] 未找到退货待商家收货标签，跳过筛选")
            await asyncio.sleep(2)
            logger.info(f"[after-sale][perf] waiting_tab_ready elapsed={time.perf_counter() - step_t0:.2f}s")

            # 选择每页20条
            logger.info("[after-sale] 设置每页20条...")
            step_t0 = time.perf_counter()
            try:
                page_size_btn = page.locator(
                    "xpath=//span[@class='auxo-select-selection-item' and contains(@title,'条/页')]"
                ).first
                if await page_size_btn.is_visible(timeout=3000):
                    await page_size_btn.click()
                    await asyncio.sleep(0.5)
                    option_20 = page.locator(
                        'xpath=//div[contains(@class,"auxo-select-item-option") and @title="20 条/页"]'
                    ).first
                    if await option_20.is_visible(timeout=2000):
                        await option_20.click()
                        await asyncio.sleep(2)
                        logger.info("[after-sale] 已选择20条/页")
            except Exception as e:
                logger.warning(f"[after-sale] 设置每页20条失败: {e}")
            logger.info(f"[after-sale][perf] page_size_setup elapsed={time.perf_counter() - step_t0:.2f}s")

            page_num = 1
            total_checked = 0
            stopped = False
            while page_num <= 50:
                page_t0 = time.perf_counter()
                logger.info(f"[after-sale] === 第 {page_num} 页 (已累计退款 {total_checked} 条) ===")
                rows = page.locator(
                    "xpath=//tr[contains(@class,'auxo-table-row')]//div[text()='待商家收货']"
                )
                page_matched = 0
                for i in range(100):
                    # 每9行预加载：把当前行滚入视图触发虚拟滚动加载下一批
                    if i > 0 and i % 9 == 0:
                        await rows.nth(i - 1).scroll_into_view_if_needed()
                        await asyncio.sleep(1)
                    if await rows.nth(i).count() == 0:
                        logger.info(f"[after-sale] 已处理全部 {i} 行")
                        break
                    row_div = rows.nth(i)
                    row_t0 = time.perf_counter()
                    try:
                        # 1️⃣ 先检查倒计时 < 3天（第一个 ≥3天 → 停止）
                        import re
                        order_snippet = (await row_div.locator("xpath=ancestor::tr").first.text_content() or "")[:60].replace("\n", " ")
                        row_text = (await row_div.locator("xpath=ancestor::tr").first.text_content() or "")
                        m = re.search(r'(\d+)\s*天\s*(\d+)\s*小时\s*(\d+)?\s*分?\s*后自动同意', row_text)
                        if m:
                            days = int(m.group(1))
                            deadline_ok = days < 3
                            logger.info(f"[after-sale] 第{i+1}条「{order_snippet}」倒计时: {m.group(0)} → {'<3天 符合' if deadline_ok else '≥3天 停止'}")
                        else:
                            logger.info(f"[after-sale] 第{i+1}条「{order_snippet}」未找到倒计时，默认放行")
                            deadline_ok = True

                        if not deadline_ok:
                            stopped = True
                            break

                        # 2️⃣ 再检查"已发货/已签收"
                        shipped = row_div.locator(
                            "xpath=ancestor::tr//span[text()='已发货' or text()='已签收']"
                        )
                        if await shipped.count() == 0:
                            logger.info(f"[after-sale] 第{i+1}条 未检测到'已发货'或'已签收'，跳过")
                            continue

                        await shipped.first.click()
                        await asyncio.sleep(2)

                        # 判断签收状态：必须是「已签收」才继续
                        sign_el = page.locator(
                            'xpath=//div[@class="auxo-timeline-item-content"]//h5[text()="已签收"]'
                        ).first
                        if await sign_el.count() == 0:
                            logger.info(f"[after-sale] 第{i+1}条 未找到'已签收'，跳过")
                            try:
                                close_btn = page.locator(
                                    "xpath=//button[@class='auxo-drawer-close']"
                                ).first
                                if await close_btn.count() > 0 and await close_btn.is_visible(timeout=2000):
                                    await close_btn.click()
                                    await asyncio.sleep(0.5)
                            except Exception:
                                pass
                            continue
                        logger.info(f"[after-sale] 第{i+1}条 已签收符合条件")

                        # 抓取物流时间线前两段文字：第 1 段已签收 + 第 2 段待取件。
                        # 不用整个 drawer，避免更下面无关物流节点误命中。
                        text = ""
                        timeline_texts = []
                        timeline_selectors = [
                            "xpath=(//div[contains(@class,'auxo-drawer')]//div[contains(@class,'auxo-timeline-item-content')])",
                            "xpath=(//div[contains(@class,'auxo-drawer')]//ul/li)",
                        ]
                        for sel in timeline_selectors:
                            try:
                                items = page.locator(sel)
                                count = await items.count()
                                for j in range(min(count, 2)):
                                    t = (await items.nth(j).text_content() or "").strip()
                                    if t:
                                        timeline_texts.append(t)
                                if timeline_texts:
                                    break
                            except Exception:
                                continue
                        text = "\n".join(timeline_texts)
                        if not text:
                            logger.warning(f"[after-sale] 第{i+1}条 未抓到物流前两段文本，跳过关键字匹配")

                        hit_keywords = [kw for kw in KEYWORDS if kw in text]
                        if hit_keywords:
                            logger.info(f"[after-sale] 第{i+1}条 匹配: {' '.join(hit_keywords)}，勾选复选框...")
                            # 关闭详情弹窗
                            try:
                                close_btn = page.locator(
                                    "xpath=//button[@class='auxo-drawer-close']"
                                ).first
                                if await close_btn.count() > 0 and await close_btn.is_visible(timeout=2000):
                                    await close_btn.click()
                                    await asyncio.sleep(0.5)
                            except Exception:
                                pass
                            # 勾选复选框：div→ancestor::tr(level-1)→preceding-sibling::tr(level-0)
                            try:
                                checkbox = row_div.locator(
                                    "xpath=ancestor::tr[1]/preceding-sibling::tr[1]//label[contains(@class,'auxo-checkbox-wrapper')]"
                                ).first
                                if await checkbox.count() > 0 and await checkbox.is_visible(timeout=3000):
                                    await checkbox.click()
                                    await asyncio.sleep(0.3)
                                    page_matched += 1
                                    logger.info(f"[after-sale] 第{i+1}条 已勾选")
                                    matched.append({
                                        "index": len(matched) + 1,
                                        "keywords": hit_keywords,
                                        "text": text[:200],
                                        "checked": True,
                                    })
                            except Exception as e:
                                logger.warning(f"[after-sale] 第{i+1}条 勾选失败: {e}")
                        else:
                            logger.info(f"[after-sale] 第{i+1}条 未匹配 ({len(hit_keywords)}/{len(KEYWORDS)})，跳过")

                        # 关闭详情弹窗（兜底）
                        try:
                            close_btn = page.locator(
                                "xpath=//button[@class='auxo-drawer-close']"
                            ).first
                            if await close_btn.count() > 0 and await close_btn.is_visible(timeout=2000):
                                await close_btn.click()
                                await asyncio.sleep(0.5)
                        except Exception:
                            pass
                    except Exception as e:
                        logger.warning(f"[after-sale] 第{i+1}条处理失败: {e}")
                        continue
                    finally:
                        logger.info(f"[after-sale][perf] row {i+1} elapsed={time.perf_counter() - row_t0:.2f}s")

                logger.info(
                    f"[after-sale][perf] page {page_num} scan matched={page_matched} "
                    f"elapsed={time.perf_counter() - page_t0:.2f}s"
                )

                if stopped:
                    if page_matched > 0:
                        logger.info(f"[after-sale] 遇 ≥3天，本页已勾选 {page_matched} 条，先批量退款再停止")
                    else:
                        logger.info("[after-sale] 遇 ≥3天 订单，停止所有处理")
                        break

                # 本页有勾选 → 批量同意退款 → 等页面刷新 → 重新扫描本页
                if page_matched > 0:
                    logger.info(f"[after-sale] 本页勾选 {page_matched} 条，批量退款...")
                    batch_t0 = time.perf_counter()
                    batch_btn = page.locator(
                        'xpath=//button[span[text()="批量同意退款"]]'
                    ).first
                    if await batch_btn.count() == 0:
                        logger.error("[after-sale] 未找到批量同意退款按钮，退出")
                        break
                    await batch_btn.click()
                    await asyncio.sleep(1)
                    # 可能有两种确认按钮，逐个尝试
                    confirm_xpaths = [
                        'xpath=//button[span[text()="确认退款"]]',
                        'xpath=//button[span[text()="确定"]]',
                    ]
                    clicked = False
                    for cx in confirm_xpaths:
                        confirm_btn = page.locator(cx).first
                        if await confirm_btn.count() > 0 and await confirm_btn.is_visible(timeout=3000):
                            await confirm_btn.click()
                            clicked = True
                            break
                    if not clicked:
                        logger.error("[after-sale] 未找到确认退款按钮，退出")
                        break
                    logger.info("[after-sale] 已确认退款，等待7秒...")
                    try:
                        await confirm_btn.wait_for(state="hidden", timeout=5000)
                    except Exception:
                        pass
                    await asyncio.sleep(7)
                    total_checked += page_matched
                    logger.info(f"[after-sale][perf] batch_refund elapsed={time.perf_counter() - batch_t0:.2f}s")
                    logger.info(f"[after-sale] 退款完成 (本页{page_matched}条 / 累计{total_checked}条)，重新扫描本页...")
                    if stopped:
                        logger.info("[after-sale] 已完成批量退款，停止处理")
                        break
                    continue

                # 本页没有勾选 → 检查是否还有下一页（兜底）
                next_btn = page.locator(
                    "xpath=//li[@title=\"下一页\"]/button[not(@disabled) and not(contains(@class,\"disabled\"))]"
                )
                if await next_btn.count() > 0:
                    page_num += 1
                    if page_num > 50:
                        logger.warning("[after-sale] 已翻 50 页，强制停止")
                        break
                    step_t0 = time.perf_counter()
                    await next_btn.first.click()
                    await asyncio.sleep(3)
                    logger.info(f"[after-sale][perf] next_page elapsed={time.perf_counter() - step_t0:.2f}s")
                else:
                    logger.info("[after-sale] 无下一页，处理完成")
                    break

        finally:
            if context is not None:
                try:
                    await context.close()
                except Exception as close_err:
                    logger.warning(f"[after-sale] 关闭上下文失败（已忽略）: {close_err}")
            if browser is not None:
                try:
                    await browser.close()
                except Exception as close_err:
                    logger.debug(f"[after-sale] 关闭浏览器失败（已忽略）: {close_err}")
            if playwright is not None:
                try:
                    await playwright.stop()
                except Exception as close_err:
                    logger.debug(f"[after-sale] 停止 Playwright 失败（已忽略）: {close_err}")
    except Exception as e:
        logger.exception(f"[after-sale] 执行失败: {e}")
        logger.info(f"[after-sale][perf] total elapsed={time.perf_counter() - rpc_t0:.2f}s")
        return {"ok": False, "error": str(e)[:500], "matched": matched}

    checked_count = sum(1 for m in matched if m.get("checked"))
    logger.info(f"[after-sale] 完成: 匹配 {len(matched)} 条, 已勾选 {checked_count} 条（已批量退款）")
    logger.info(f"[after-sale][perf] total elapsed={time.perf_counter() - rpc_t0:.2f}s")
    return {"ok": True, "total_matched": len(matched), "checked": checked_count, "matched": matched, "keywords": KEYWORDS}
