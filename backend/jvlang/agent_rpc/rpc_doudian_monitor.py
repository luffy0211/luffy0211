"""Agent RPC: rpc_doudian_monitor"""
import os

async def rpc_doudian_monitor(params: dict) -> dict:
    """抓取抖店商品列表（商品级销量/价格/库存），供服务器端监控匹配"""
    from crawler.doudian_product_crawler import DoudianProductCrawler
    from config import DOUDIAN_STATE_FILE, get_state_file

    account_name = params.get("account_name")
    state_file = get_state_file("doudian", account_name) if account_name else DOUDIAN_STATE_FILE

    if not os.path.exists(state_file):
        return {"ok": False, "error": f"抖店未登录: {state_file}"}

    crawler = DoudianProductCrawler(
        state_file=state_file,
        foreground=params.get("browser_mode") == "foreground",
    )
    products = await crawler.run()
    return {"ok": True, "products": products, "account_name": account_name}
