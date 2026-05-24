"""Prompt 模板系统 — 基于 40+ 社区最佳实践优化

核心原则（来自 fal.ai / OpenAI Cookbook / Picsart / Pixo 等）:
1. 结构化: Scene→Subject→Details→Composition→Lighting→Style→Constraints
2. 视觉事实替代赞美词: 不写"8K超高清"而写"85mm f/2.8, golden hour backlight"
3. 摄影语言: 焦距/光圈/光线方向/皮肤纹理/面料细节
4. 分离"改变"与"保留": change only X, keep everything else identical
5. 反AI脸: visible skin texture, natural asymmetry, no heavy retouching
6. 200-400 words sweet spot
"""
import json
import random

# ── 随机词库 ──
EYE_TYPES = ["bright almond-shaped eyes", "round expressive eyes", "sparkling dark brown eyes"]
FACE_TYPES = ["round soft cheeks with natural baby fat", "heart-shaped face with gentle features", "chubby cherubic face"]
HAIR_STYLES_GIRL = [
    "long natural waves tied in high double ponytails with soft flyaways",
    "chin-length bob with baby bangs, slightly messy natural texture",
    "long hair in a loose side braid with wispy strands framing the face",
    "high ponytail with soft curls at the ends, natural volume",
]
HAIR_STYLES_BOY = [
    "natural dark brown short crop, slightly tousled",
    "clean crew cut with soft texture",
    "casual side-swept short hair, natural finish",
]
EXPRESSIONS = [
    "genuine joyful laugh, eyes crinkling naturally, unposed",
    "soft relaxed smile, looking slightly away from camera, candid",
    "curious glance to the side, natural childlike wonder",
    "bright happy expression mid-play, not looking at the camera, documentary style",
]


def height_to_age(height_str: str) -> str:
    try:
        h = int(height_str.replace("cm", "").split(";")[0].strip())
    except (ValueError, IndexError):
        return "5"
    if h <= 90: return "3"
    if h <= 110: return "5"
    if h <= 130: return "8"
    return "12"


def generate_model_params(gender: str) -> dict:
    is_boy = "男" in gender
    return {
        "eye": random.choice(EYE_TYPES),
        "face": random.choice(FACE_TYPES),
        "hair": random.choice(HAIR_STYLES_BOY if is_boy else HAIR_STYLES_GIRL),
        "expression": random.choice(EXPRESSIONS),
    }


# ═══════════════════════════════════════════════════════════════
# 四个场景模板 — 全部用英文（GPT Image 2 英文 prompt 效果显著优于中文）
# 参考图策略: "Reference image is the garment source — preserve every detail exactly"
# ═══════════════════════════════════════════════════════════════

OUTDOOR_TEMPLATE = """Editorial children's fashion photograph, outdoor lifestyle shot.

Image 1 is the garment reference — preserve every detail of the clothing exactly as shown: exact colors ({colors}), exact print pattern ({pattern}), collar design ({collar}), sleeve style ({sleeve}), fabric material ({fabric}), all button/zipper/decoration placement. DO NOT change any clothing detail. The garment must be reproduced with total fidelity.
{model_ref_line}
Model: {age}-year-old {gender}, East Asian, natural healthy skin with visible texture — not airbrushed. {face}, {eye}, {hair}, {expression}. Natural child proportions, no adult-like posing.

Scene: Outdoor park garden on a sunny spring day. Soft golden hour sunlight filtering through trees, natural dappled light on the ground. Green grass, scattered pink flowers in the background. The child is naturally interacting with the environment — walking, picking flowers, or playing. Not stiff studio posing.

Composition: Full body shot, eye-level camera angle, 85mm lens at f/2.8, shallow depth of field with gently blurred background. Subject centered but with breathing room above and on sides.

Styling: {shoes}. Hair slightly windswept, natural. No heavy styling products visible.

Style: Candid lifestyle children's fashion photography. Shot on location. Natural light only. Slight film grain texture. Warm neutral color grade. The image should feel like a real photograph, not a CGI render. Photorealistic.

Constraints: no watermark, no logo, no text, no deformed limbs, no adult, no other children, no heavy makeup, no heavy retouching, no plastic skin, no CGI look, no airbrushing. The clothing details must match the reference image exactly.

Aspect ratio {ratio}."""

STUDIO_TEMPLATE = """E-commerce product photography, clean white-background packshot with child model.

Image 1 is the garment reference — preserve every detail of the clothing exactly as shown: the complete garment ({garment_type}), exact colors ({colors}), exact print pattern ({pattern}), collar design ({collar}), sleeve style ({sleeve}), fabric ({fabric}), {key_features}. DO NOT change any clothing detail. The garment must be reproduced with total fidelity.
{model_ref_line}
Model: {age}-year-old {gender}, East Asian, natural skin with visible pores and subtle texture — not smoothed or plastic. {face}, {eye}, {hair}, {expression}. Natural standing posture, arms relaxed at sides, feet shoulder-width apart. Child body proportions, not mini-adult.

Scene: Pure white seamless backdrop (#FFFFFF). Professional studio lighting setup — large softbox from front-left at 45 degrees, fill reflector on the right side for subtle shadow detail, hair light from above-rear. Clean 5% opacity drop shadow beneath feet on white floor. No background gradient.

Composition: Full body front-facing shot, eye-level camera height, 85mm lens at f/8 for full sharpness on the garment. Product centered, occupying 60-65% of frame height. Equal breathing room left/right/top.

Styling: {shoes}. Clean and minimal. Hair neat but natural — some flyaways visible, not helmet-like.

Style: Clean commercial e-commerce children's fashion photography. Zara Kids catalog style. Accurate color reproduction. Photorealistic — indistinguishable from a real studio photograph. No CGI, no 3D render.

Constraints: no watermark, no logo, no brand tag visible, no background elements (keep pure white), no clothing detail drift, no color shift, no extra props, no heavy makeup, no plastic skin, no CGI artifacts, no airbrushing.

Aspect ratio 1:1."""

INDOOR_TEMPLATE = """Lifestyle children's fashion photograph, warm indoor home setting.

Image 1 is the garment reference — preserve every detail of the clothing exactly as shown: exact colors ({colors}), exact print pattern ({pattern}), collar design ({collar}), sleeve style ({sleeve}), fabric ({fabric}). DO NOT change any clothing detail. The garment must be reproduced with total fidelity.
{model_ref_line}
Model: {age}-year-old {gender}, East Asian, real skin with natural texture — visible pores, slight natural flush on cheeks. {face}, {eye}, {hair}, {expression}. The child looks comfortable and at home, engaged in a quiet activity — flipping through a book, playing with wooden toys, or sitting on the floor. Genuine candid moment, not a posed studio shot.

Scene: {scene_detail}. Large window on one side with soft natural daylight streaming in, creating gentle shadows. Light wood flooring, minimal furniture — a low shelf with children's books, a soft rug, maybe a small plant. Warm cream and beige color palette. Cozy but not cluttered. The window shows a soft blurred view of trees outside.

Composition: Medium full-body shot, slightly lower angle (shot from child's eye level, approximately 1m height). 50mm lens at f/2.0, moderate depth of field. The child occupies about 50% of the frame, naturally integrated into the room — not floating or superimposed.

Styling: {shoes}. Comfortable, lived-in look. Hair naturally styled, slightly messy from play.

Style: Warm lifestyle family photography. Documentary editorial style. Soft natural window light only — no studio lighting. Muted warm color palette with natural contrast. The image should feel like a frame from a real family photo session. Photorealistic.

Constraints: no watermark, no logo, no text, no adult in frame, no clothing detail alteration, no heavy makeup, no studio lighting look, no CGI, no airbrushing, no plastic skin, no posed/stiff expression.

Aspect ratio 3:4."""

STORE_TEMPLATE = """Premium children's fashion boutique photograph, editorial brand campaign.

Image 1 is the garment reference — preserve every detail of the clothing exactly as shown: exact colors ({colors}), exact print pattern ({pattern}), collar design ({collar}), sleeve style ({sleeve}), fabric ({fabric}), all trims and decorations. DO NOT change any clothing detail. The garment must be reproduced with total fidelity.
{model_ref_line}
Model: {age}-year-old {gender}, East Asian, natural skin texture visible in close-up — not retouched. {face}, {eye}, {hair}, {expression}. The child has a gentle confidence, looking at the camera with a soft natural expression. Not a professional model stare — more like a child who's comfortable and curious.

Scene: High-end children's clothing boutique interior. Warm white track lighting from ceiling highlighting the clothing. Left side: minimal wooden display rack with coordinated outfits in complementary colors (not the same garment). Right side: large floor-to-ceiling window revealing a soft blurred street view — trees and pedestrians in winter light. Warm-toned accent wall, light wood flooring with a subtle matte finish. The store feels curated but welcoming — not too precious or unapproachable.

Composition: Medium full-body shot from a slight upward angle — shot from approximately 80cm height to give the child a confident presence. 50mm lens at f/3.5, moderate depth of field. Subject positioned slightly left of center, with the boutique space visible to the right.

Styling: {shoes}. Polished but not overdressed. A simple accessory like a small hair clip or a casual watch. The styling should enhance — not distract from — the garment.

Style: Premium children's brand campaign photography. Mix of controlled boutique lighting and natural window light. Rich warm-neutral color palette. Deep blacks, creamy whites, natural skin tones. The image should read as "editorial brand campaign" — elevated but authentic. Photorealistic.

Constraints: no watermark, no logo on garment, no price tags visible, no other customers, no cash register, no sale signage, no clothing detail alteration, no heavy makeup, no CGI artifacts, no airbrushing, no adult.

Aspect ratio 3:4."""

TEMPLATES = {
    "outdoor": OUTDOOR_TEMPLATE,
    "studio": STUDIO_TEMPLATE,
    "indoor": INDOOR_TEMPLATE,
    "store": STORE_TEMPLATE,
}


MODEL_REF_LINE = "Image 2 is the model reference — use this exact same child as the model. Preserve her face identity, skin tone, facial features, and hairstyle exactly. She is the model wearing the garment from Image 1."


def build_prompt(scene: str, product, model_params: dict, image_index: int, has_model_image: bool = False) -> str:
    """组装完整 prompt（英文）"""
    features = json.loads(product.ai_features_json or "{}")
    gender = "girl" if ("女" in (product.gender or "")) else "boy"
    age = height_to_age(product.height or "")
    colors = features.get("colors_detail") or (product.color or "")
    pattern = features.get("pattern_detail", "match reference image exactly")
    collar = features.get("collar", "match reference image exactly")
    sleeve = features.get("sleeve", "match reference image exactly")
    fabric = features.get("fabric_texture") or (product.fabric or product.material or "match reference image exactly")
    key_features = features.get("key_features", "")
    garment_type = features.get("garment_type") or product.title or ""

    shoes_girl = "white canvas sneakers with lace-trimmed ankle socks, slightly worn-in look. A small hair clip or simple headband."
    shoes_boy = "white clean sneakers, no-show socks. Simple and minimal."
    shoes = shoes_girl if gender == "girl" else shoes_boy

    model_ref_line = MODEL_REF_LINE + "\n" if has_model_image else ""

    indoor_scenes = [
        "A bright modern children's bedroom with a low wooden bed, soft pastel bedding, a woven rug, and morning light through sheer curtains",
        "A sunny living room corner with a mid-century armchair, a wooden bookshelf filled with children's picture books, and warm afternoon light",
        "A cozy reading nook by a bay window, floor cushions in soft textures, potted plants, gentle diffused daylight",
        "A clean Scandinavian-style playroom with light wood floors, minimal toy storage, and a large window overlooking a garden",
    ]
    outdoor_scenes = [
        "a sun-dappled community park with old oak trees, soft grass, and wildflowers along the path edge",
        "a botanical garden pathway with flowering shrubs, a small wooden bench, and filtered golden hour light",
        "an open grassy meadow with scattered dandelions, distant tree line, and soft late-afternoon sun",
        "a family backyard garden with a wooden fence, climbing roses, and warm natural sunlight",
    ]

    template = TEMPLATES[scene]
    prompt = template.format(
        age=age, gender=gender,
        eye=model_params["eye"], face=model_params["face"],
        hair=model_params["hair"], expression=model_params["expression"],
        colors=colors, pattern=pattern, collar=collar, sleeve=sleeve,
        fabric=fabric, key_features=key_features, garment_type=garment_type,
        shoes=shoes,
        model_ref_line=model_ref_line,
        scene_detail=random.choice(indoor_scenes if scene == "indoor" else outdoor_scenes),
        ratio={"studio": "1:1", "outdoor": "1:1", "indoor": "3:4", "store": "3:4"}[scene],
    )
    return prompt
