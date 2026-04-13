"""测试 BiRefNet 背景去除功能"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from services.rembg_service import RembgService
from PIL import Image

def test_birefnet():
    """测试 BiRefNet 去背景"""

    # 使用一个现有的模板图片作为测试
    test_image_path = "outputs/template_library/variant_07_rose_gold.png"

    if not os.path.exists(test_image_path):
        print(f"Test image not found: {test_image_path}")
        return False

    print(f"Reading test image: {test_image_path}")
    with open(test_image_path, "rb") as f:
        image_bytes = f.read()

    print("Initializing RembgService...")
    service = RembgService()

    print("Removing background with BiRefNet...")
    try:
        result_bytes = service.remove_background_bria(image_bytes)

        # 保存结果
        output_path = "outputs/test_birefnet_output.png"
        with open(output_path, "wb") as f:
            f.write(result_bytes)

        # 验证 alpha 通道
        img = Image.open(output_path)
        has_alpha = "A" in img.getbands()

        print(f"\nSuccess!")
        print(f"   Output file: {output_path}")
        print(f"   Image mode: {img.mode}")
        print(f"   Has alpha channel: {has_alpha}")
        print(f"   Image size: {img.size}")

        return has_alpha

    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_birefnet()
    exit(0 if success else 1)
