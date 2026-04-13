#!/usr/bin/env python3
"""
批量去除模板背景，转换为透明PNG
"""
import os
from PIL import Image
from rembg import remove
import io

INPUT_DIR = "outputs/template_library"
OUTPUT_DIR = "outputs/template_library_transparent"
os.makedirs(OUTPUT_DIR, exist_ok=True)

def remove_background(input_path: str, output_path: str):
    """使用 rembg 去除背景。"""
    with open(input_path, "rb") as f:
        input_data = f.read()

    # 使用 rembg 去除背景
    output_data = remove(input_data)

    # 保存为透明PNG
    with open(output_path, "wb") as f:
        f.write(output_data)

def main():
    files = [f for f in os.listdir(INPUT_DIR) if f.endswith('.png')]
    total = len(files)

    print(f"[INFO] Processing {total} template files...")
    print(f"[INFO] Input: {INPUT_DIR}")
    print(f"[INFO] Output: {OUTPUT_DIR}\n")

    for i, filename in enumerate(files, 1):
        input_path = os.path.join(INPUT_DIR, filename)
        output_path = os.path.join(OUTPUT_DIR, filename)

        print(f"[{i}/{total}] Processing: {filename}")

        try:
            remove_background(input_path, output_path)

            # 验证输出
            img = Image.open(output_path)
            has_alpha = "A" in img.getbands()
            print(f"  [OK] Saved: {output_path} (Alpha: {has_alpha})\n")

        except Exception as e:
            print(f"  [ERROR] Failed: {e}\n")
            continue

    print(f"\n[OK] Background removal complete!")
    print(f"[OK] Transparent templates saved to: {OUTPUT_DIR}")

if __name__ == "__main__":
    main()
