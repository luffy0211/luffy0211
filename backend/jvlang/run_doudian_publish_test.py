"""快速测试抖店图文发布器"""
import asyncio
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

CZY_STATE = os.path.join(_HERE, "state", "doudian_state.json")
if not os.path.exists(CZY_STATE):
    print("抖店 state 不存在，尝试用项目内的")
    CZY_STATE = os.path.join(_HERE, "state", "doudian_state.json")
if not os.path.exists(CZY_STATE):
    print(f"state 文件都找不到，请确认已登录抖店")
    sys.exit(1)

# 找测试图片
import json
_HERE = os.path.dirname(os.path.abspath(__file__))
test_images = []
tp = os.path.join(_HERE, "txt33_products.json")
if os.path.exists(tp):
    with open(tp, "r", encoding="utf-8") as f:
        data = json.load(f)
        if data and isinstance(data, list):
            item = data[0]
            img_path = item.get("image_path", "")
            if os.path.isdir(img_path):
                for f in os.listdir(img_path)[:9]:
                    fp = os.path.join(img_path, f)
                    if fp.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                        test_images.append(fp)

if not test_images:
    # 桌面童装目录
    DESKTOP = os.path.join(os.path.expanduser("~"), "Desktop")
    for d in [os.path.join(DESKTOP, "童装")]:
        if os.path.isdir(d):
            for f in os.listdir(d)[:9]:
                fp = os.path.join(d, f)
                if fp.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                    test_images.append(fp)
            if test_images:
                break

if not test_images:
    print("没找到测试图片")
    sys.exit(1)

print(f"图片: {len(test_images)} 张")
print(f"state: {CZY_STATE}")

from uploader.doudian_image_text_publisher_v2 import publish

async def main():
    result = await publish(
        title="女童夏装连衣裙 韩版甜美公主裙",
        content="这款裙子太适合夏天啦！轻薄透气，宝宝穿上超可爱~ #女童夏装 #儿童连衣裙 #韩版童装",
        images=test_images[:9],
        state_file=CZY_STATE,
        product_keyword="6183",
        music_keyword="轻盈质感片段",
        dry_run=True,
        keep_open=True,
    )
    print(result)

asyncio.run(main())
