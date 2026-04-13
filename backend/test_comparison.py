"""完整测试：对比 rembg 和 BiRefNet 的背景去除效果"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from services.rembg_service import RembgService
from PIL import Image
import time

def test_comparison():
    """对比 rembg 和 BiRefNet 的效果"""

    test_image_path = "outputs/template_library/variant_07_rose_gold.png"

    if not os.path.exists(test_image_path):
        print(f"Test image not found: {test_image_path}")
        return False

    print("=" * 60)
    print("Background Removal Comparison: rembg vs BiRefNet")
    print("=" * 60)

    with open(test_image_path, "rb") as f:
        image_bytes = f.read()

    service = RembgService()

    # Test 1: rembg (original)
    print("\n[1/2] Testing rembg (original method)...")
    start_time = time.time()
    try:
        rembg_result = service.remove_background(image_bytes)
        rembg_time = time.time() - start_time

        output_path = "outputs/comparison_rembg.png"
        with open(output_path, "wb") as f:
            f.write(rembg_result)

        img = Image.open(output_path)
        print(f"  Status: SUCCESS")
        print(f"  Time: {rembg_time:.2f}s")
        print(f"  Output: {output_path}")
        print(f"  Mode: {img.mode}")
        print(f"  Size: {img.size}")
    except Exception as e:
        print(f"  Status: FAILED - {e}")
        rembg_time = None

    # Test 2: BiRefNet (new method)
    print("\n[2/2] Testing BiRefNet (new method)...")
    start_time = time.time()
    try:
        birefnet_result = service.remove_background_bria(image_bytes)
        birefnet_time = time.time() - start_time

        output_path = "outputs/comparison_birefnet.png"
        with open(output_path, "wb") as f:
            f.write(birefnet_result)

        img = Image.open(output_path)
        print(f"  Status: SUCCESS")
        print(f"  Time: {birefnet_time:.2f}s")
        print(f"  Output: {output_path}")
        print(f"  Mode: {img.mode}")
        print(f"  Size: {img.size}")
    except Exception as e:
        print(f"  Status: FAILED - {e}")
        birefnet_time = None

    # Summary
    print("\n" + "=" * 60)
    print("Summary")
    print("=" * 60)
    print(f"Original image: {test_image_path}")
    print(f"\nrembg output:    outputs/comparison_rembg.png")
    print(f"BiRefNet output: outputs/comparison_birefnet.png")

    if rembg_time and birefnet_time:
        print(f"\nPerformance:")
        print(f"  rembg:    {rembg_time:.2f}s")
        print(f"  BiRefNet: {birefnet_time:.2f}s")
        if birefnet_time < rembg_time:
            speedup = rembg_time / birefnet_time
            print(f"  BiRefNet is {speedup:.1f}x faster")
        else:
            slowdown = birefnet_time / rembg_time
            print(f"  BiRefNet is {slowdown:.1f}x slower")

    print("\nPlease visually compare the two outputs to verify edge quality.")
    print("BiRefNet should have cleaner edges, especially around fine details.")

    return True

if __name__ == "__main__":
    test_comparison()
