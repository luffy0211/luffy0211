#!/usr/bin/env python3
"""
快速测试文字素材生成效果
"""
import asyncio
import os
from services.gemini_service import GeminiImageService
import base64

# Gemini 配置（复用 routers/try_on.py 中的环境变量）
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "sk-yn3wTAHzJ1vlAMG2L1ofhMkRtsVWr9jAiKeo06R5ua3zdcPJ")
GEMINI_BASE_URL = os.environ.get("GEMINI_BASE_URL", "https://new.apipudding.com")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "[官逆C]Nano banana pro(大香蕉)")

OUTPUT_DIR = "outputs"

# 模板提示词定义
TEMPLATE_PROMPTS = {
    "sale": (
        "Create a premium, modern promotional text design with TRANSPARENT background only.\n\n"
        "CONTENT:\n"
        "- Main headline: 春季大促 (in elegant modern sans-serif, 60-80px, slightly bold)\n"
        "- Secondary: 仅限3天 (smaller, 28-35px, supporting)\n"
        "- CTA: 全场满199减30 (highlight, 32-40px, bold)\n\n"
        "DESIGN APPROACH:\n"
        "- Modern luxury aesthetic: clean typography, refined spacing\n"
        "- Color palette: warm gradient from coral-red to peach-orange (premium feel, not garish)\n"
        "- Subtle decorative elements: minimalist geometric accents, thin elegant lines (NO heavy graphics)\n"
        "- Typography: Use modern sans-serif with consistent visual hierarchy\n"
        "- Effects: Very subtle glow or soft shadow on text (sophisticated, not cartoonish)\n\n"
        "STRICT REQUIREMENTS:\n"
        "- Background: PURE TRANSPARENT (PNG alpha channel)\n"
        "- No solid background shapes\n"
        "- No clutter, no discount badges, no starburst graphics\n"
        "- Professional e-commerce quality (luxury brand level)\n"
        "- Canvas: 1600x1600px, design optimized for upper-left to center placement\n"
        "- Similar aesthetic to high-end Taobao Tmall brands"
    ),

    "new": (
        "Create a sleek, contemporary NEW PRODUCT announcement design with TRANSPARENT background only.\n\n"
        "CONTENT:\n"
        "- Main headline: 新品上市 (modern sans-serif, 65-85px, refined weight)\n"
        "- Secondary: 限时首发 (25-32px, elegant)\n"
        "- Tertiary: 专属福利 (25-32px, highlight)\n\n"
        "DESIGN APPROACH:\n"
        "- Aesthetic: Minimalist luxury, contemporary brand feel\n"
        "- Color palette: Cool tones - slate blue, soft teal, cream accents (premium & modern)\n"
        "- Decoration: Ultra-minimal - perhaps one thin accent line, refined geometric shape (modern design)\n"
        "- Typography: Sans-serif, high quality, clear hierarchy\n"
        "- Effects: Subtle depth via thin strokes, NO glow, NO shadows\n\n"
        "STRICT REQUIREMENTS:\n"
        "- Background: PURE TRANSPARENT ONLY\n"
        "- No badges, no icons, no cartoon elements\n"
        "- Spacing: generous, breathing room between elements\n"
        "- Professional lifestyle brand quality\n"
        "- Canvas: 1600x1600px, flexible composition\n"
        "- Comparable to luxury fashion brand promotions"
    ),

    "quality": (
        "Create a refined, trustworthy QUALITY ASSURANCE design with TRANSPARENT background only.\n\n"
        "CONTENT:\n"
        "- Main headline: 品质保证 (elegant serif or refined sans-serif, 60-75px)\n"
        "- Secondary: 精选面料 (32-40px)\n"
        "- Tertiary: 环保认证 (30-38px)\n\n"
        "DESIGN APPROACH:\n"
        "- Aesthetic: Premium heritage, trustworthy, sophisticated\n"
        "- Color palette: Warm neutrals - warm grey, natural beige, muted sage green (premium material feel)\n"
        "- Decoration: Minimalist - perhaps a thin ornamental line or simple certificate-style accent (sophisticated, not playful)\n"
        "- Typography: Refined, high-quality typeface, excellent letterform clarity\n"
        "- Effects: Elegant minimal styling, very subtle\n\n"
        "STRICT REQUIREMENTS:\n"
        "- Background: PURE TRANSPARENT ONLY\n"
        "- No cartoonish elements, no colorful graphics\n"
        "- Upscale, understated luxury\n"
        "- Perfect spacing and alignment\n"
        "- Canvas: 1600x1600px\n"
        "- Premium children's apparel brand level quality"
    ),

    "limited": (
        "Create a dynamic, attention-commanding LIMITED TIME FLASH SALE design with TRANSPARENT background only.\n\n"
        "CONTENT:\n"
        "- Main headline: 限时秒杀 (bold modern sans-serif, 70-90px, strong weight)\n"
        "- Secondary: 仅剩2小时 (38-48px, bold, creates urgency)\n"
        "- Tertiary: 库存有限 (32-40px)\n\n"
        "DESIGN APPROACH:\n"
        "- Aesthetic: Modern urgency, contemporary commercial, energetic but not crude\n"
        "- Color palette: Rich jewel-tone red (not neon), deep orange, gold accents (premium urgency)\n"
        "- Decoration: Minimal geometric accents - thin lines, subtle directional elements (dynamic, not busy)\n"
        "- Typography: Bold modern sans-serif, clear & punchy\n"
        "- Effects: Subtle motion-like visual rhythm, thin elegant strokes\n\n"
        "STRICT REQUIREMENTS:\n"
        "- Background: PURE TRANSPARENT ONLY\n"
        "- NO flashing graphics, NO starburst, NO cheap timer images\n"
        "- Modern luxury urgency, not discount store energy\n"
        "- Compelling but refined\n"
        "- Canvas: 1600x1600px\n"
        "- Comparable to high-end flash sale campaigns (SSENSE, Dover Street Market style)"
    ),
}

async def test_template_generation():
    """Generate sample templates for testing."""

    service = GeminiImageService(
        api_key=GEMINI_API_KEY,
        base_url=GEMINI_BASE_URL,
        model=GEMINI_MODEL,
    )

    try:
        for style_name, prompt in TEMPLATE_PROMPTS.items():
            print(f"\n[{style_name.upper()}] Generating...")

            result_b64 = await service.generate_image(
                prompt=prompt,
                ref_images_b64=None,  # No reference images
                max_retries=2,
            )

            # Save result
            result_bytes = base64.b64decode(result_b64)
            output_file = os.path.join(OUTPUT_DIR, f"template_test_{style_name}.png")
            with open(output_file, "wb") as f:
                f.write(result_bytes)

            print(f"[OK] Saved: {output_file}")
            print(f"  Size: {len(result_bytes)} bytes")

    finally:
        await service.close()

if __name__ == "__main__":
    print("Testing template generation...")
    print(f"Gemini API: {GEMINI_BASE_URL}")
    print(f"Model: {GEMINI_MODEL}")
    asyncio.run(test_template_generation())
    print("\n[OK] Test complete! Check outputs/ directory for PNG files.")
