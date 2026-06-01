"""Agent RPC: rpc_qianniu_monitor — 抓取千牛出售中商品列表（30天销量/库存）"""
import logging
import os

logger = logging.getLogger("agent.rpc_qianniu_monitor")

QIANNIU_SHELF_URL = "https://myseller.taobao.com/home.htm/SellManage/on_sale"


async def rpc_qianniu_monitor(params: dict) -> dict:
    """抓取千牛商品列表，供服务器端监控匹配"""
    from config import QIANNIU_STATE_FILE, get_state_file

    account_name = params.get("account_name")
    state_file = get_state_file("qianniu", account_name) if account_name else QIANNIU_STATE_FILE

    if not os.path.exists(state_file):
        return {"ok": False, "error": f"千牛未登录: {state_file}"}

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
            await force_page_foreground(page, "qianniu monitor initial")

        try:
            page_num = 1
            while True:
                url = f"{QIANNIU_SHELF_URL}?current={page_num}&pageSize=20"
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                await page.wait_for_timeout(3000)
                if foreground:
                    await force_page_foreground(page, f"qianniu monitor page {page_num}")

                # 等表格出现
                try:
                    await page.wait_for_selector("tr.next-table-row", timeout=15000)
                except Exception:
                    break
                await page.wait_for_timeout(1000)

                # JS 提取当前页数据
                page_data = await page.evaluate("""() => {
                    const rows = document.querySelectorAll('tr.next-table-row');
                    const items = [];
                    for (const row of rows) {
                        const titleEl = row.querySelector('a.title-link');
                        if (!titleEl) continue;
                        const title = (titleEl.textContent || '').trim();
                        if (!title) continue;

                        const stockEl = row.querySelector('.quantity');
                        const stock = parseInt(stockEl?.textContent?.trim()) || 0;

                        // 30日销量 (.text-async-label)
                        const sales30El = row.querySelector('.text-async-label');
                        const sales_30d = parseInt(sales30El?.textContent?.trim()) || 0;

                        // 商品ID — 千牛列表常见: 标题链接的 data-id 或 href 中的 id 参数
                        let product_id = '';
                        const href = titleEl.getAttribute('href') || '';
                        const idMatch = href.match(/[?&]id=(\d+)/);
                        if (idMatch) product_id = idMatch[1];
                        if (!product_id) {
                            const dataId = titleEl.getAttribute('data-id') || row.getAttribute('data-id') || '';
                            product_id = dataId;
                        }

                        items.push({title, sales_30d, stock, product_id});
                    }
                    return items;
                }""")
                products.extend(page_data)
                logger.info(f"千牛抓取第{page_num}页 {len(page_data)} 件 (累计 {len(products)})")

                if len(page_data) < 20:
                    break
                page_num += 1

        except Exception as e:
            logger.error(f"千牛监控抓取异常: {e}")
        finally:
            try:
                await context.close()
            except Exception:
                pass
            try:
                await browser.close()
            except Exception:
                pass

    logger.info(f"千牛监控完成: {len(products)} 件商品")
    return {"ok": True, "products": products, "account_name": account_name}
