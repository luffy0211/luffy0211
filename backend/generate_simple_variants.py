#!/usr/bin/env python3
"""
基于参考图生成简单变体：只改颜色、字体、周边英文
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

# 简单变体定义
SIMPLE_VARIANTS = [
    {"id": "variant_47_steel_blue", "color": "steel blue and silver grey tones", "english": "MODERN CLASSIC"},
    {"id": "variant_48_terracotta", "color": "terracotta and burnt orange tones", "english": "EARTHY VIBE"},
    {"id": "variant_49_mint_cream", "color": "mint cream and pale green tones", "english": "SOFT BREEZE"},
    {"id": "variant_50_ruby_wine", "color": "ruby wine and deep red tones", "english": "RICH STYLE"},
    {"id": "variant_51_sky_grey", "color": "sky grey and cloud white tones", "english": "LIGHT TOUCH"},
    {"id": "variant_52_sunset_pink", "color": "sunset pink and coral tones", "english": "GLOW TIME"},
    {"id": "variant_53_forest_moss", "color": "forest moss and deep green tones", "english": "NATURE PURE"},
    {"id": "variant_54_royal_purple", "color": "royal purple and amethyst tones", "english": "REGAL CHOICE"},
    {"id": "variant_55_butter_yellow", "color": "butter yellow and cream tones", "english": "SUNNY MOOD"},
    {"id": "variant_56_ocean_teal", "color": "ocean teal and aquamarine tones", "english": "DEEP BLUE"},
    {"id": "variant_57_rose_quartz", "color": "rose quartz and soft pink tones", "english": "GENTLE LOVE"},
    {"id": "variant_58_bronze_gold", "color": "bronze and antique gold tones", "english": "VINTAGE CHARM"},
    {"id": "variant_59_ice_mint", "color": "ice mint and frost green tones", "english": "COOL FRESH"},
    {"id": "variant_60_cherry_blossom", "color": "cherry blossom pink and white tones", "english": "SPRING BLOOM"},
    {"id": "variant_61_graphite_black", "color": "graphite and charcoal black tones", "english": "DARK EDGE"},
    {"id": "variant_62_peach_cream", "color": "peach cream and apricot tones", "english": "SOFT GLOW"},
    {"id": "variant_63_sapphire_blue", "color": "sapphire blue and deep azure tones", "english": "GEM QUALITY"},
    {"id": "variant_64_lime_green", "color": "lime green and citrus tones", "english": "ZESTY PICK"},
    {"id": "variant_65_mauve_purple", "color": "mauve and dusty purple tones", "english": "VINTAGE ROSE"},
    {"id": "variant_66_sand_beige", "color": "sand beige and desert tan tones", "english": "DESERT CALM"},
]

def build_simple_variant_prompt(variant: dict) -> str:
    """生成简单变体提示词：只改颜色、字体、英文。"""
    return (
        f"Using Image 1 as the exact design template, create a variant with MINIMAL changes.\n\n"
        f"KEEP EXACTLY THE SAME:\n"
        f"- Overall layout and composition\n"
        f"- Design structure and element positions\n"
        f"- Decorative elements (lines, shapes, ornaments)\n"
        f"- Chinese text content and hierarchy\n"
        f"- Transparent background\n\n"
        f"CHANGE ONLY:\n"
        f"1. Color scheme: Change to {variant['color']}\n"
        f"2. Font style: Use a different but equally elegant font\n"
        f"3. English text: Replace any English text with \"{variant['english']}\"\n\n"
        f"REQUIREMENTS:\n"
        f"- Background: PURE TRANSPARENT (PNG alpha)\n"
        f"- Canvas: 1600x1600px\n"
        f"- Maintain the same premium quality and sophistication\n"
        f"- Only make the three changes listed above\n"
        f"- Everything else should look identical to Image 1"
    )

async def generate_simple_variants():
    """生成简单变体（并发）。"""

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
        print(f"[INFO] Generating {len(SIMPLE_VARIANTS)} simple variants (concurrent)...")
        print(f"[INFO] Reference image: {ref_image_path}")
        print(f"[INFO] Output directory: {OUTPUT_DIR}\n")

        # 并发生成所有变体
        async def generate_one(variant, index):
            print(f"[{index}/{len(SIMPLE_VARIANTS)}] Starting: {variant['id']}")
            print(f"  Color: {variant['color']}")
            print(f"  English: {variant['english']}")

            try:
                prompt = build_simple_variant_prompt(variant)
                result_b64 = await service.generate_image(
                    prompt=prompt,
                    ref_images_b64=[ref_b64],
                    max_retries=2,
                )

                # Save result
                result_bytes = base64.b64decode(result_b64)
                output_file = os.path.join(OUTPUT_DIR, f"{variant['id']}.png")
                with open(output_file, "wb") as f:
                    f.write(result_bytes)

                print(f"  [OK] Saved: {output_file} ({len(result_bytes)} bytes)\n")
                return True

            except Exception as e:
                print(f"  [ERROR] Failed: {e}\n")
                return False

        # 并发执行所有任务
        tasks = [generate_one(v, i) for i, v in enumerate(SIMPLE_VARIANTS, 1)]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        success_count = sum(1 for r in results if r is True)
        print(f"\n[OK] Generation complete! {success_count}/{len(SIMPLE_VARIANTS)} succeeded")

    finally:
        await service.close()

    print(f"[OK] Generated templates saved to: {OUTPUT_DIR}")

if __name__ == "__main__":
    print("=" * 60)
    print("Simple Template Variant Generator")
    print("=" * 60)
    print(f"Gemini API: {GEMINI_BASE_URL}")
    print(f"Model: {GEMINI_MODEL}\n")
    asyncio.run(generate_simple_variants())
