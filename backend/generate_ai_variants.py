#!/usr/bin/env python3
"""
让AI根据参考图自动生成多种风格变体
"""
import asyncio
import os
from services.gemini_service import GeminiImageService
import base64

# Gemini 配置
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "sk-yn3wTAHzJ1vlAMG2L1ofhMkRtsVWr9jAiKeo06R5ua3zdcPJ")
GEMINI_BASE_URL = os.environ.get("GEMINI_BASE_URL", "https://new.apipudding.com")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "[官逆C]Nano banana pro(大香蕉)")

OUTPUT_DIR = "outputs/template_library"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# AI自动生成的变体数量
NUM_VARIANTS = 8

def build_variant_generation_prompt(variant_num: int) -> str:
    """让AI根据参考图创造变体。"""
    return (
        f"You are a professional graphic designer. Image 1 is a premium text design template.\n\n"
        f"TASK: Create a NEW design variant (variation #{variant_num}) inspired by Image 1's style.\n\n"
        f"KEEP THE SAME:\n"
        f"- Overall elegant, sophisticated aesthetic\n"
        f"- Professional typography approach\n"
        f"- Premium brand quality\n"
        f"- Layout structure and spacing principles\n"
        f"- Transparent background (PNG alpha)\n\n"
        f"CHANGE/VARY:\n"
        f"- Color scheme: Choose a DIFFERENT color palette (warm/cool/neutral tones)\n"
        f"- Decorative elements: Vary the style of lines, shapes, or ornaments\n"
        f"- Text content: Create appropriate promotional text for a children's fashion brand\n"
        f"- Visual mood: Each variant should have its own personality (energetic/elegant/playful/trustworthy)\n\n"
        f"REQUIREMENTS:\n"
        f"- Background: PURE TRANSPARENT only\n"
        f"- Canvas: 1600x1600px\n"
        f"- Maintain the same level of sophistication as Image 1\n"
        f"- Each variant should be distinctly different from Image 1 but equally professional\n"
        f"- Text should be in Chinese, suitable for e-commerce promotion"
    )

async def generate_ai_variants():
    """让AI自动生成多个变体。"""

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
        print(f"[INFO] Generating {NUM_VARIANTS} AI-created variants...")
        print(f"[INFO] Reference image: {ref_image_path}")
        print(f"[INFO] Output directory: {OUTPUT_DIR}\n")

        for i in range(1, NUM_VARIANTS + 1):
            print(f"[{i}/{NUM_VARIANTS}] Generating variant #{i}...")

            prompt = build_variant_generation_prompt(i)

            try:
                result_b64 = await service.generate_image(
                    prompt=prompt,
                    ref_images_b64=[ref_b64],
                    max_retries=2,
                )

                # Save result
                result_bytes = base64.b64decode(result_b64)
                output_file = os.path.join(OUTPUT_DIR, f"variant_{i:02d}.png")
                with open(output_file, "wb") as f:
                    f.write(result_bytes)

                print(f"  [OK] Saved: {output_file} ({len(result_bytes)} bytes)\n")

            except Exception as e:
                print(f"  [ERROR] Failed: {e}\n")
                continue

    finally:
        await service.close()

    print(f"\n[OK] AI variant generation complete!")
    print(f"[OK] Generated templates saved to: {OUTPUT_DIR}")

if __name__ == "__main__":
    print("=" * 60)
    print("AI Template Variant Generator")
    print("=" * 60)
    print(f"Gemini API: {GEMINI_BASE_URL}")
    print(f"Model: {GEMINI_MODEL}\n")
    asyncio.run(generate_ai_variants())
