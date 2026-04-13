"""
Test: generate one main hero image from 3 SKU scene images.
Uses the first scene image as the hero (person on one side),
and places other girls from the remaining scene images into the same background.
"""
import asyncio
import base64
import os
import uuid

from services.gemini_service import GeminiImageService

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "sk-yn3wTAHzJ1vlAMG2L1ofhMkRtsVWr9jAiKeo06R5ua3zdcPJ")
GEMINI_BASE_URL = os.environ.get("GEMINI_BASE_URL", "https://new.apipudding.com")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "[官逆C]Nano banana pro(大香蕉)")

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "outputs")

# The 3 latest scene images
SCENE_IMAGES = [
    os.path.join(OUTPUT_DIR, "13f58572_scene.png"),  # scene 1 - use as hero/background
    os.path.join(OUTPUT_DIR, "39551258_scene.png"),  # scene 2
    os.path.join(OUTPUT_DIR, "ad8c1359_scene.png"),  # scene 3
]

HERO_MAIN_PROMPT = (
    "Create a professional children's fashion e-commerce hero image using the provided reference photos.\n\n"

    "LAYOUT — This is the most important requirement:\n"
    "The girl from Image 1 is the HERO / main character. She must be prominently featured on the LEFT side "
    "of the image, occupying roughly 50-60% of the frame width. Show her from mid-thigh or knees up "
    "(half-body to three-quarter shot), large and close to the camera, so her outfit details are clearly visible. "
    "She faces slightly toward the center of the image.\n\n"

    "The girls from Image 2 and Image 3 are SUPPORTING characters. Place them on the RIGHT side of the image. "
    "IMPORTANT SIZE: The supporting girls should be relatively LARGE — each one should be about 70-80% "
    "of the hero girl's height, NOT tiny. They should be clearly visible full-body shots where you can "
    "see their outfit details.\n"
    "IMPORTANT POSITION: ALL girls' feet (both hero and supporting) must touch the VERY BOTTOM EDGE "
    "of the image. No empty space below their feet. The ground line is at the bottom border of the canvas.\n"
    "Each supporting girl must have a thin white border outline (approximately 5 pixels wide) around her figure, "
    "as if she has been carefully outlined with a fine white stroke — this is a deliberate stylistic choice "
    "commonly seen in children's fashion e-commerce hero images. The white outline should follow the contour "
    "of each supporting girl's body cleanly.\n\n"

    "POSES & EXPRESSIONS — Make the image feel alive and natural:\n"
    "Each girl MUST have a DIFFERENT, lively pose — avoid stiff or mannequin-like standing. "
    "NO two girls should share the same pose or gesture.\n\n"

    "CRITICAL POSE RESTRICTIONS — DO NOT use any pose that changes how the clothing looks:\n"
    "- FORBIDDEN: spinning, twirling, rotating — these make skirts flare out and change the garment silhouette\n"
    "- FORBIDDEN: sitting, squatting, crouching, kneeling — these bunch up and distort the clothing shape\n"
    "- FORBIDDEN: extreme bending, leaning far forward/backward — these stretch or compress the fabric unnaturally\n"
    "- FORBIDDEN: any pose where the outfit wrinkles, bunches, flares, or looks different from the reference photo\n"
    "ALL girls MUST be STANDING UPRIGHT. The clothing must hang and drape exactly as it does in the reference photo.\n\n"

    "ALLOWED natural standing pose variations (subtle, upper-body only):\n"
    "- Tilt head slightly to one side with a bright smile\n"
    "- Place one hand on hip while standing straight\n"
    "- Rest one hand lightly on the opposite arm\n"
    "- Arms relaxed naturally at sides with a cheerful expression\n"
    "- Slight weight shift to one leg (but both feet still on ground, body still upright)\n"
    "- One hand touching hair lightly\n"
    "These are SMALL, SUBTLE variations — the body stays upright and the clothing silhouette stays identical to the reference.\n\n"

    "Facial expressions should be varied — happy smile, playful grin, sweet laugh, confident look — "
    "each girl should have her own unique expression.\n\n"

    "STRICT PRESERVATION — What must NOT change:\n"
    "- FACE: Each girl's face shape, facial features, hairstyle, hair color, and skin tone must be "
    "EXACTLY the same as in her original reference image. The face must be recognizably the same person.\n"
    "- CLOTHING: Each girl's outfit must be a PIXEL-PERFECT match to her original image — "
    "same color, same pattern/print, same fabric texture, same collar style, same sleeves, "
    "same buttons, same hem, same embroidery, same every design detail. "
    "The clothing is the product being sold — it must not change at all.\n"
    "- WHAT CAN CHANGE: Only the pose/gesture and facial expression may differ from the reference. "
    "The background comes from Image 1's scene. Everything else stays identical.\n\n"

    "BACKGROUND — Keep the ENTIRE background, scene, lighting from Image 1 exactly as-is. "
    "Do NOT replace, change, or modify the background. The hero girl stays in her original position within that scene.\n\n"

    "Critical rules:\n"
    "- Do NOT split the image into panels, sections, or a grid\n"
    "- Do NOT create a collage layout\n"
    "- ALL feet must be at the very bottom edge of the image — no gap below feet\n"
    "- Every girl must have a UNIQUE pose — no repeated poses\n"
    "- Clothing and face identity must be preserved exactly from reference images\n"
    "- ONE single cohesive image with the hero girl large on the left, supporting girls on the right with white outlines\n"
    "- The final result should look like a professional children's fashion e-commerce main listing image\n\n"

    "Photography style: 35mm wide-angle lens, professional children's fashion campaign, "
    "natural lighting, suitable as a Douyin/Taobao main product listing hero image."
)


async def main():
    # Load scene images as base64
    images_b64 = []
    for path in SCENE_IMAGES:
        with open(path, "rb") as f:
            images_b64.append(base64.b64encode(f.read()).decode())
        print(f"Loaded: {path}")

    service = GeminiImageService(
        api_key=GEMINI_API_KEY,
        base_url=GEMINI_BASE_URL,
        model=GEMINI_MODEL,
    )

    try:
        print("Generating hero main image...")
        result_b64 = await service.generate_image(
            prompt=HERO_MAIN_PROMPT,
            ref_images_b64=images_b64,
            max_retries=3,
        )

        result_bytes = base64.b64decode(result_b64)
        output_id = str(uuid.uuid4())[:8]

        # Detect format
        if result_bytes[:4] == b"\x89PNG":
            ext = "png"
        else:
            ext = "jpg"

        output_path = os.path.join(OUTPUT_DIR, f"{output_id}_hero_main_test.{ext}")
        with open(output_path, "wb") as f:
            f.write(result_bytes)

        print(f"Done! Saved to: {output_path}")
        print(f"URL: /outputs/{output_id}_hero_main_test.{ext}")

    finally:
        await service.close()


if __name__ == "__main__":
    asyncio.run(main())
