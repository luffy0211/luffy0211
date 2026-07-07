"""快速验证 doudian_product_crawler.py。"""
import asyncio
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

    label, state_file = doudian_states[1] if len(doudian_states) > 1 else doudian_states[0]
    print(f"Testing: {label} ({state_file})")

    crawler = DoudianProductCrawler(state_file=state_file)
    products = await crawler.run()

    print(f"\nTotal: {len(products)} products")
    total_sales = sum(p.get("sales_30d", 0) or 0 for p in products)
    print(f"Total 30d sales: {total_sales}")

    if products:
        print("\nFirst 3:")
        for i, p in enumerate(products[:3], 1):
            print(f"  {i}. [sales={p.get('sales_30d', 0)}] {p.get('title', 'N/A')[:80]}")


if __name__ == "__main__":
    asyncio.run(main())
