#!/usr/bin/env python3
"""
批量生成文字模板库
基于成功的设计风格，生成多种颜色、样式、场景的模板变体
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

# 模板变体定义
TEMPLATE_VARIANTS = [
    {
        "id": "warm_sale",
        "name": "暖色促销",
        "main_text": "春季大促",
        "sub_text": "全场满199减30",
        "color_scheme": "warm coral pink and peach tones",
        "style": "energetic and inviting",
    },
    {
        "id": "cool_new",
        "name": "冷色新品",
        "main_text": "新品上市",
        "sub_text": "限时首发 专属福利",
        "color_scheme": "cool blue and teal tones",
        "style": "modern and fresh",
    },
    {
        "id": "neutral_quality",
        "name": "中性品质",
        "main_text": "品质保证",
        "sub_text": "精选面料 A类品质",
        "color_scheme": "warm beige, cream, and soft tan",
        "style": "elegant and trustworthy",
    },
    {
        "id": "red_urgent",
        "name": "红色紧急",
        "main_text": "限时秒杀",
        "sub_text": "仅剩2小时 库存有限",
        "color_scheme": "rich red and gold accents",
        "style": "urgent and compelling",
    },
    {
        "id": "purple_luxury",
        "name": "紫色奢华",
        "main_text": "尊享特权",
        "sub_text": "会员专属 限量发售",
        "color_scheme": "deep purple and rose gold",
        "style": "luxurious and exclusive",
    },
    {
        "id": "green_eco",
        "name": "绿色环保",
        "main_text": "环保认证",
        "sub_text": "天然面料 安全无害",
        "color_scheme": "soft sage green and natural tones",
        "style": "natural and reassuring",
    },
    {
        "id": "orange_energy",
        "name": "橙色活力",
        "main_text": "活力上新",
        "sub_text": "夏日必备 清凉舒适",
        "color_scheme": "vibrant orange and sunny yellow",
        "style": "energetic and playful",
    },
    {
        "id": "pink_sweet",
        "name": "粉色甜美",
        "main_text": "甜美风尚",
        "sub_text": "少女心爆棚 超级可爱",
        "color_scheme": "soft pink and cream white",
        "style": "sweet and charming",
    },
]

def build_variant_prompt(variant: dict) -> str:
    """为每个变体构建提示词。"""
    return (
        f"Create a premium promotional text design with TRANSPARENT background, "
        f"using the elegant design approach from Image 1 as style reference.\n\n"
        f"TEXT CONTENT:\n"
        f"- Main headline: {variant['main_text']}\n"
        f"- Supporting text: {variant['sub_text']}\n\n"
        f"DESIGN SPECIFICATIONS:\n"
        f"- Color scheme: {variant['color_scheme']}\n"
        f"- Visual style: {variant['style']}\n"
        f"- Match the sophisticated typography and layout approach from Image 1\n"
        f"- Keep the same elegant decorative elements (thin lines, geometric accents)\n"
        f"- Maintain professional spacing and hierarchy\n\n"
        f"REQUIREMENTS:\n"
        f"- Background: PURE TRANSPARENT (PNG alpha channel)\n"
        f"- Premium luxury brand quality\n"
        f"- Canvas: 1600x1600px\n"
        f"- Clear visual distinction between main and supporting text\n"
        f"- Sophisticated, not cheap or cartoonish"
    )

async def generate_template_library():
    """批量生成模板库。"""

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
        print(f"[INFO] Generating {len(TEMPLATE_VARIANTS)} template variants...")
        print(f"[INFO] Reference image: {ref_image_path}")
        print(f"[INFO] Output directory: {OUTPUT_DIR}\n")

        for i, variant in enumerate(TEMPLATE_VARIANTS, 1):
            print(f"[{i}/{len(TEMPLATE_VARIANTS)}] Generating: {variant['name']} ({variant['id']})")
            print(f"  Main: {variant['main_text']}")
            print(f"  Sub: {variant['sub_text']}")
            print(f"  Colors: {variant['color_scheme']}")

            prompt = build_variant_prompt(variant)

            try:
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

            except Exception as e:
                print(f"  [ERROR] Failed: {e}\n")
                continue

    finally:
        await service.close()

    print(f"\n[OK] Template library generation complete!")
    print(f"[OK] Generated templates saved to: {OUTPUT_DIR}")

if __name__ == "__main__":
    print("=" * 60)
    print("Template Library Generator")
    print("=" * 60)
    print(f"Gemini API: {GEMINI_BASE_URL}")
    print(f"Model: {GEMINI_MODEL}\n")
    asyncio.run(generate_template_library())
