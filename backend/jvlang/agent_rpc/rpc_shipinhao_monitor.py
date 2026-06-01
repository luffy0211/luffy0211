"""Agent RPC: rpc_shipinhao_monitor — 抓取视频号商品列表（销量/库存）"""
import logging
import os

logger = logging.getLogger("agent.rpc_shipinhao_monitor")

SHIPINHAO_LIST_URL = "https://store.weixin.qq.com/shop/goods/list"


async def rpc_shipinhao_monitor(params: dict) -> dict:
    """抓取视频号商品列表，供服务器端监控匹配"""
    from config import SHIPINHAO_STATE_FILE, get_state_file

    account_name = params.get("account_name")
    state_file = get_state_file("shipinhao", account_name) if account_name else SHIPINHAO_STATE_FILE

    if not os.path.exists(state_file):
        return {"ok": False, "error": f"视频号未登录: {state_file}"}

    from playwright.async_api import async_playwright
    try:
        from agent_rpc.task_browser import force_page_foreground, open_isolated_task_context
    except Exception:
        from jvlang.agent_rpc.task_browser import force_page_foreground, open_isolated_task_context

    products = []
    async with async_playwright() as p:
        foreground = params.get("browser_mode") != "hidden"
        browser, context = await open_isolated_task_context(
            p, channel="msedge", state_file=state_file, foreground=foreground, no_viewport=True
        )
        page = await context.new_page()
        if foreground:
            await force_page_foreground(page, "shipinhao monitor initial")

        try:
            await page.goto(SHIPINHAO_LIST_URL, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(5000)
            if foreground:
                await force_page_foreground(page, "shipinhao monitor list")

            page_num = 1
            while True:
                await page.wait_for_timeout(2000)

                # 检查是否在微应用内（shadow DOM）
                page_data = await page.evaluate("""() => {
                    // 先查主文档，再查 micro-app shadow DOM
                    let root = document;
                    const microApp = document.querySelector('micro-app[name="goods"]');
                    if (microApp && microApp.shadowRoot) {
                        root = microApp.shadowRoot;
                    }

                    const rows = root.querySelectorAll('tr[data-index]');
                    if (rows.length === 0) {
                        // 兜底：找所有 tr
                        const allTr = root.querySelectorAll('tr');
                        return {items: [], debug: {totalTr: allTr.length, hasMicroApp: !!microApp}};
                    }

                    const items = [];
                    for (const row of rows) {
                        const titleEl = row.querySelector('.goods_title_1');
                        if (!titleEl) continue;
                        const title = (titleEl.textContent || '').trim();
                        if (!title) continue;

                        const salesEls = row.querySelectorAll('.overview-num');
                        const sales = parseInt(salesEls[0]?.textContent?.trim()) || 0;

                        const stockEls = row.querySelectorAll('.WeChatSansStdRegular');
                        let stock = 0;
                        for (const s of stockEls) {
                            const n = parseInt(s.textContent?.trim());
                            if (!isNaN(n) && n > 0) {
                                stock = n;
                                break;
                            }
                        }

                        // 商品ID — 视频号常见: data-spu-id / data-product-id 属性
                        let product_id = '';
                        const spuId = row.getAttribute('data-spu-id') || titleEl.getAttribute('data-spu-id') || '';
                        if (spuId) product_id = spuId;
                        if (!product_id) {
                            const productId = row.getAttribute('data-product-id') || titleEl.getAttribute('data-product-id') || '';
                            product_id = productId;
                        }

                        items.push({title, sales_30d: sales, stock, product_id});
                    }
                    return {items, debug: {rows: rows.length, hasMicroApp: !!microApp}};
                }""")
                if isinstance(page_data, dict):
                    if "debug" in page_data:
                        logger.info(f"视频号调试: microApp={page_data['debug'].get('hasMicroApp')}, rows={page_data['debug'].get('rows', 0)}, totalTr={page_data['debug'].get('totalTr', 0)}")
                    page_data = page_data.get("items", page_data)
                products.extend(page_data)
                logger.info(f"视频号抓取第{page_num}页 {len(page_data)} 件 (累计 {len(products)})")

                if len(page_data) == 0:
                    break

                # 下一页
                has_next = await page.evaluate("""() => {
                    let root = document;
                    const microApp = document.querySelector('micro-app[name="goods"]');
                    if (microApp && microApp.shadowRoot) root = microApp.shadowRoot;
                    const btn = root.querySelector('.weui-desktop-pagination__btn__next');
                    if (btn && !btn.classList.contains('weui-desktop-pagination__btn__disabled')) {
                        btn.click();
                        return true;
                    }
                    return false;
                }""")
                if has_next:
                    page_num += 1
                    await page.wait_for_timeout(3000)
                else:
                    break

        except Exception as e:
            logger.error(f"视频号监控抓取异常: {e}")
        finally:
            try:
                await context.close()
            except Exception:
                pass
            try:
                await browser.close()
            except Exception:
                pass

    logger.info(f"视频号监控完成: {len(products)} 件商品")
    return {"ok": True, "products": products, "account_name": account_name}
