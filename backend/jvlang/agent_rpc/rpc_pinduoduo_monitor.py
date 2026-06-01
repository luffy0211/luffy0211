"""Agent RPC: rpc_pinduoduo_monitor — 抓取拼多多商品列表（30天销量/库存）"""
import logging
import os

logger = logging.getLogger("agent.rpc_pinduoduo_monitor")

PDD_LIST_URL = "https://mms.pinduoduo.com/goods/goods_list"


async def rpc_pinduoduo_monitor(params: dict) -> dict:
    """抓取拼多多商品列表，供服务器端监控匹配"""
    from config import PINDUODUO_STATE_FILE, get_state_file

    account_name = params.get("account_name")
    state_file = get_state_file("pinduoduo", account_name) if account_name else PINDUODUO_STATE_FILE

    if not os.path.exists(state_file):
        return {"ok": False, "error": f"拼多多未登录: {state_file}"}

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
            await force_page_foreground(page, "pinduoduo monitor initial")

        try:
            page_num = 1
            while True:
                url = f"{PDD_LIST_URL}?page={page_num}"
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                await page.wait_for_timeout(3000)
                if foreground:
                    await force_page_foreground(page, f"pinduoduo monitor page {page_num}")

                # 等表格行加载
                try:
                    await page.wait_for_selector('tr[data-testid="beast-core-table-body-tr"]', timeout=15000)
                except Exception:
                    break
                await page.wait_for_timeout(1000)

                page_data = await page.evaluate("""() => {
                    const rows = document.querySelectorAll('tr[data-testid="beast-core-table-body-tr"]');
                    const items = [];
                    for (const row of rows) {
                        const titleEl = row.querySelector('.goods-name');
                        if (!titleEl) continue;
                        const title = (titleEl.textContent || '').trim();
                        if (!title) continue;

                        const tds = row.querySelectorAll('td');
                        // col 3 = 总库存, col 6 = 30日销量
                        const stock = parseInt(tds[3]?.textContent?.trim()) || 0;
                        const sales = parseInt(tds[6]?.textContent?.trim()) || 0;

                        // 商品ID — 常见: data-goods-id 属性、或链接中的 goods_id 参数
                        let product_id = '';
                        const goodsId = row.getAttribute('data-goods-id') || titleEl.getAttribute('data-goods-id') || '';
                        if (goodsId) product_id = goodsId;
                        if (!product_id) {
                            const linkEl = row.querySelector('a[href*="goods_id"]');
                            if (linkEl) {
                                const href = linkEl.getAttribute('href') || '';
                                const m = href.match(/goods_id[=:](\d+)/);
                                if (m) product_id = m[1];
                            }
                        }
                        // tr 上可能有 data-goods-id
                        const rowGoodsId = row.closest('[data-goods-id]');
                        if (!product_id && rowGoodsId) {
                            product_id = rowGoodsId.getAttribute('data-goods-id') || '';
                        }

                        items.push({title, sales_30d: sales, stock, product_id});
                    }
                    return items;
                }""")
                products.extend(page_data)
                logger.info(f"拼多多抓取第{page_num}页 {len(page_data)} 件 (累计 {len(products)})")

                if len(page_data) == 0:
                    break

                # 检查是否有下一页
                has_next = await page.evaluate("""() => {
                    const active = document.querySelector('.PB_currentPage_5-188-0, [class*="currentPage"]');
                    return active !== null;
                }""")
                if has_next and len(page_data) >= 20:
                    page_num += 1
                else:
                    break

        except Exception as e:
            logger.error(f"拼多多监控抓取异常: {e}")
        finally:
            try:
                await context.close()
            except Exception:
                pass
            try:
                await browser.close()
            except Exception:
                pass

    logger.info(f"拼多多监控完成: {len(products)} 件商品")
    return {"ok": True, "products": products, "account_name": account_name}
