"""简单测试 - 直接调用函数"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from routers.text_template import ApplyTemplateRequest, apply_template
import asyncio

async def test():
    req = ApplyTemplateRequest(
        main_image_url="/outputs/024bebcc_hero_1.png",
        template_url="/outputs/template_library/variant_07_rose_gold.png",
        position_x=0.5,
        position_y=0.15,
        scale=0.4
    )

    result = await apply_template(req)
    print(f"\nResult: {result}")

if __name__ == "__main__":
    asyncio.run(test())
