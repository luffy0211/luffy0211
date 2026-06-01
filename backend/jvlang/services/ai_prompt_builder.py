"""GPT Image 2 编辑模式 Prompt 构建器"""
import random


def build_edit_prompts(gender: str = "") -> list[dict]:
    is_boy = "男" in (gender or "")

    model = (
        "young East Asian girl, age 5-7, round soft cheeks, bright eyes, "
        "long dark hair, natural child proportions, visible skin texture"
        if not is_boy else
        "young East Asian boy, age 5-7, short dark hair, natural skin, "
        "expressive eyes, child proportions"
    )

    quality = (
        "Photorealistic children's fashion e-commerce photo. Real photo, not CGI. "
        "Natural skin texture, no watermarks, no text, no logos, no plastic skin."
    )

    poses = [
        "standing facing camera, both hands in pockets, gentle smile, full body front",
        "standing weight on one leg, hand on hip, looking slightly to side",
        "standing arms crossed loosely, head tilted, warm smile",
        "standing hands behind back, leaning forward slightly, curious",
        "standing holding hem of garment, gentle sway, shy smile looking down",
        "standing on tiptoes reaching up, arms extended, joyful expression",
        "crouching touching a flower, focused gentle expression, 3/4 view",
        "sitting cross-legged on ground, hands on knees, looking up sweet smile",
        "sitting leaning back on hands, legs stretched out, looking at sky, relaxed",
        "sitting sideways one knee bent, arm on knee, gazing into distance, thoughtful",
        "kneeling on one knee, hand on other knee, looking at camera, bright smile",
        "walking toward camera mid-stride, arms swinging, bright genuine smile",
        "spinning around, garment flaring out, arms out, joyful laughing",
        "running forward light steps, hair flowing, big smile, dynamic action",
        "jumping both feet off ground, arms raised, pure joy, freeze-frame",
        "side profile view hands gently touching a flower, soft natural smile",
        "profile view by tree, one hand touching surface, elegant silhouette",
        "low angle shot, standing tall hands on hips, confident bright smile",
        "sitting on low wall, legs dangling, hands beside, relaxed candid",
        "leaning against tree, one foot crossed, arms relaxed, casual editorial",
        "clapping hands with excitement, big smile, playful energy",
        "holding small flower in both hands, looking down gently, soft expression",
        "waving at someone off-camera, bright smile, natural candid greeting",
    ]

    p1 = (
        f"IMAGE 1 is the exact clothing to wear — a children's garment photographed "
        f"on white background. IMAGE 2 is the child model to use. IMAGE 3 is the scene "
        f"background to keep. "
        f"Dress the child from IMAGE 2 in the garment from IMAGE 1. The garment must be "
        f"reproduced exactly — identical colors, identical pattern, identical fabric, "
        f"identical collar, identical sleeves, identical every detail. "
        f"Place this child into the exact scene from IMAGE 3. "
        f"Copy the exact pose, body position, and posture from IMAGE 3 — same angle, "
        f"same everything. Only swap the person. "
        f"The child is a {model}. "
        f"Keep IMAGE 3 background, lighting, shadows, colors exactly the same. "
        f"{quality}"
    )

    pose_2 = random.choice(poses)
    pose_3 = random.choice([p for p in poses if p != pose_2] or poses)

    p2 = (
        f"IMAGE 1 is the exact clothing to wear. IMAGE 2 is the child model. "
        f"IMAGE 3 is the scene background to keep. "
        f"Dress the child from IMAGE 2 in the garment from IMAGE 1 — identical clothing "
        f"as the first image, no changes. "
        f"Place this child into the exact scene from IMAGE 3. "
        f"New pose: {pose_2}. "
        f"The child is a {model}. "
        f"Keep IMAGE 3 background, lighting, shadows, colors exactly the same. "
        f"Same location, different moment. "
        f"{quality}"
    )

    p3 = (
        f"IMAGE 1 is the exact clothing to wear. IMAGE 2 is the child model. "
        f"IMAGE 3 is the scene background to keep. "
        f"Dress the child from IMAGE 2 in the garment from IMAGE 1 — identical clothing "
        f"as before, no changes. "
        f"Place this child into the exact scene from IMAGE 3. "
        f"New pose: {pose_3}. "
        f"The child is a {model}. "
        f"Keep IMAGE 3 background, lighting, shadows, colors exactly the same. "
        f"Same location, another shot. "
        f"{quality}"
    )

    ref_guard = (
        " Use IMAGE 3 only for background, lighting, camera angle, composition, and pose. "
        "Never copy clothing, shoes, hats, bags, accessories, outfit colors, logos, or "
        "person identity from IMAGE 3. IMAGE 1 always wins for every visible garment detail."
    )
    p1 = p1.replace(
        "same everything. Only swap the person.",
        "similar pose and camera angle only."
    ) + ref_guard
    p2 += ref_guard
    p3 += ref_guard

    return [
        {"label": "同姿势", "prompt": p1},
        {"label": pose_2[:25], "prompt": p2},
        {"label": pose_3[:25], "prompt": p3},
    ]


def build_prompt(scene: str, product, model_params: dict, image_index: int, has_model_image: bool = False) -> str:
    return build_edit_prompts(product.gender or "")[image_index % 3]["prompt"]


def generate_model_params(gender: str) -> dict:
    return {"gender": gender}
