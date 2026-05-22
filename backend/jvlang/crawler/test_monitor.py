"""
监控测试：抓取各店商品 + 销量，输出 JSON（不去重）。
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from jvlang.crawler.doudian_product_crawler import DoudianProductCrawler
import config


async def main():
    state_dir = config.STATE_DIR
    doudian_states = []
    for f in os.listdir(state_dir):
        if f.startswith("doudian") and f.endswith("_state.json"):
            label = f.replace("doudian_", "").replace("_state.json", "") or "default"
            doudian_states.append((label, os.path.join(state_dir, f)))

    if not doudian_states:
        print("No doudian state files found")
        return

    all_products = []

    for label, state_file in doudian_states:
        print(f"\n{'='*60}")
        print(f"Crawling: {label}")
        print(f"{'='*60}")

        crawler = DoudianProductCrawler(state_file=state_file, dedup=False)
        products = await crawler.run()

        for p in products:
            p["shop_name"] = label

        total_sales = sum(p.get("sales_30d", 0) or 0 for p in products)
        print(f"Shop {label}: {len(products)} products, total 30d sales: {total_sales}")
        all_products.extend(products)

    # 不去重，直接输出
    output = {
        "total_products": len(all_products),
        "total_sales_30d": sum(p.get("sales_30d", 0) or 0 for p in all_products),
        "products": all_products,
    }

    out_path = os.path.join(os.path.dirname(__file__), "monitor_test_output.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\nOutput saved to: {out_path}")
    print(f"Total: {len(all_products)} products, {output['total_sales_30d']} sales")


if __name__ == "__main__":
    asyncio.run(main())
