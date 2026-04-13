#!/usr/bin/env python3
import asyncio
import os
from services.gemini_service import GeminiImageService
import base64

# Gemini 配置（复用 routers/try_on.py 中的环境变量）
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "sk-yn3wTAHzJ1vlAMG2L1ofhMkRtsVWr9jAiKeo06R5ua3zdcPJ")
GEMINI_BASE_URL = os.environ.get("GEMINI_BASE_URL", "https://new.apipudding.com")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "[官逆C]Nano banana pro(大香蕉)")

OUTPUT_DIR = "outputs"

def build_text_replacement_prompt(text_lines: list[str]) -> str:
    """用提示词在参考设计上替换文字。"""
    text_content = "\n".join(f"- {line}" for line in text_lines)

    return (
        f"You are a professional text replacement designer. Use Image 1 as the exact template/design reference.\n\n"
        f"TASK: Replace ONLY the text in Image 1 with the new text below.\n\n"
        f"NEW TEXT CONTENT:\n{text_content}\n\n"
        f"REQUIREMENTS:\n"
        f"- Keep ALL design elements exactly the same: layout, colors, fonts, decorations, spacing, backgrounds\n"
        f"- Replace only the TEXT with the new content above\n"
        f"- Maintain the exact same visual style, hierarchy, and aesthetic\n"
        f"- Match the font style, size relationships, and color from Image 1\n"
        f"- Keep any decorative elements (lines, shapes, ornaments) in their exact positions\n"
        f"- DO NOT change the design, colors, or layout\n"
        f"- Output should look like Image 1 with only the text swapped\n\n"
        f"STRICT:\n"
        f"- Background must remain TRANSPARENT (PNG alpha)\n"
        f"- Preserve every design detail except the text content"
    )

async def test_user_text_generation():
    """测试用户自定义文字生成。"""

    # 用户提供的文字
    user_text = [
        "上新！春夏家居服~",
        "舒适面料 A类品质"
    ]

    # 读取参考设计图
    ref_image_path = "C:\\Users\\Administrator\\Pictures\\export.png"
    with open(ref_image_path, "rb") as f:
        ref_b64 = base64.b64encode(f.read()).decode()

    service = GeminiImageService(
        api_key=GEMINI_API_KEY,
        base_url=GEMINI_BASE_URL,
        model=GEMINI_MODEL,
    )

    try:
        print("[INFO] Generating custom text template...")
        print(f"[INFO] Text: {user_text}")
        print(f"[INFO] Using reference image: {ref_image_path}")

        prompt = build_text_replacement_prompt(user_text)
        result_b64 = await service.generate_image(
            prompt=prompt,
            ref_images_b64=[ref_b64],
            max_retries=2,
        )

        # Save result
        result_bytes = base64.b64decode(result_b64)
        output_file = os.path.join(OUTPUT_DIR, "custom_text_template.png")
        with open(output_file, "wb") as f:
            f.write(result_bytes)

        print(f"[OK] Saved: {output_file}")
        print(f"  Size: {len(result_bytes)} bytes")

    finally:
        await service.close()

if __name__ == "__main__":
    print("Testing custom text template generation...")
    print(f"Gemini API: {GEMINI_BASE_URL}")
    print(f"Model: {GEMINI_MODEL}")
    asyncio.run(test_user_text_generation())
    print("\n[OK] Test complete! Check outputs/custom_text_template.png")
