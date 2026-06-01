"""Quick dry-run for Qianniu image-text publishing."""
import asyncio
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

STATE = os.path.join(_HERE, "state", "qianniu_state.json")
if not os.path.exists(STATE):
    STATE = os.path.join(_HERE, "state", "qianniu_czy_state.json")
if not os.path.exists(STATE):
    print(f"千牛 state 文件不存在: {STATE}")
    sys.exit(1)

test_images = []
tp = os.path.join(_HERE, "txt33_products.json")
if os.path.exists(tp):
    with open(tp, "r", encoding="utf-8") as f:
        data = json.load(f)
        if data and isinstance(data, list):
            img_path = data[0].get("image_path", "")
            if os.path.isdir(img_path):
                for name in os.listdir(img_path)[:9]:
                    fp = os.path.join(img_path, name)
                    if fp.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                        test_images.append(fp)

if not test_images:
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    for folder in [os.path.join(desktop, "童装")]:
        if os.path.isdir(folder):
            for root, _, files in os.walk(folder):
                for name in files:
                    fp = os.path.join(root, name)
                    if fp.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                        test_images.append(fp)
                    if len(test_images) >= 9:
                        break
                if len(test_images) >= 9:
                    break

if not test_images:
    print("没有找到测试图片")
    sys.exit(1)

print(f"图片: {len(test_images)} 张")
print(f"state: {STATE}")

from jvlang.uploader.qianniu_image_text_publisher import publish_image_text


async def main():
    result = await publish_image_text(
        title="女童夏装连衣裙 韩版甜美公主裙",
        content="这款裙子太适合夏天啦！轻薄透气，宝宝穿上超可爱~ #女童夏装 #儿童连衣裙 #韩版童装",
        images=test_images[:9],
        state_file=STATE,
        product_keyword=os.environ.get("QIANNIU_PRODUCT_KEYWORD", "6183"),
        topic_category=os.environ.get("QIANNIU_TOPIC_CATEGORY", "母婴"),
        dry_run=True,
        keep_open=True,
    )
    print(result)


asyncio.run(main())
