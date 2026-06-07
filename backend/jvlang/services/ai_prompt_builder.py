"""GPT Image 2 编辑模式 Prompt 构建器"""
import random


SCENE_ACTIONS = [
    "standing naturally on the visible ground plane, one foot slightly forward, arms relaxed, looking toward camera",
    "walking along the visible floor or path, feet aligned to the scene perspective, arms relaxed, candid smile",
    "turning gently within the scene, weight shifting, garment moving naturally, no added props",
    "taking a small step forward in the open space, looking slightly to the side, realistic contact shadow",
    "standing near a visible wall or edge only if it already exists, hands relaxed, body angle matching the camera",
    "playful half-turn with arms slightly open, balanced on the visible ground, joyful expression",
    "looking back over shoulder while standing in the existing open area, natural child posture",
    "light skip on the visible ground, feet and shadow physically plausible, no new objects",
    "casual e-commerce pose using only open floor space, relaxed hands, warm smile",
    "gentle sway while standing, garment drape visible, realistic lighting and shadow",
]


def _scene_contract(has_scene_reference: bool) -> str:
    if has_scene_reference:
        return (
            "SCENE CONTRACT: IMAGE 3 is the only source for the location. Keep the same "
            "background layout, camera angle, focal length, lighting direction, color mood, "
            "and all existing objects from IMAGE 3. Put the child physically inside that "
            "exact location, not pasted on top. The pose must fit the visible scene "
            "geometry: feet must stand on the visible ground plane, hands may touch only "
            "visible reachable surfaces, and contact shadows must match the light. Use "
            "only real affordances already visible in IMAGE 3, such as floor, wall, step, "
            "seat, railing, doorway, or path. If IMAGE 3 has no suitable object or surface "
            "to interact with, use open-space actions only."
        )
    return (
        "SCENE CONTRACT: No scene reference image is provided. Create a simple clean "
        "children's fashion lifestyle setting with a plain floor and unobtrusive wall or "
        "soft studio background. Keep the scene minimal so the garment is the focus."
    )


def _no_extra_objects_contract(has_scene_reference: bool) -> str:
    if has_scene_reference:
        return (
            "NO EXTRA OBJECTS: Do not add trees, flowers, plants, toys, balloons, animals, "
            "extra people, furniture, benches, signs, text, logos, bags, hats, props, "
            "decorative objects, or architecture unless that exact object is already "
            "clearly visible in IMAGE 3. Do not make the child hold or touch any object "
            "unless the same object already exists in IMAGE 3 and is physically reachable. "
            "Do not invent new foreground or background elements."
        )
    return (
        "NO EXTRA OBJECTS: Do not add trees, flowers, plants, toys, balloons, animals, "
        "extra people, furniture, benches, signs, text, logos, bags, hats, props, or "
        "decorative objects. Do not make the child hold anything."
    )


def _image_roles(has_scene_reference: bool) -> str:
    if has_scene_reference:
        return (
            "IMAGE 1 is the exact clothing source. IMAGE 2 is the child model source. "
            "IMAGE 3 is the scene source. Use IMAGE 3 only for background, lighting, "
            "camera angle, composition, and real physical affordances."
        )
    return (
        "IMAGE 1 is the exact clothing source. IMAGE 2 is the child model source. "
        "No IMAGE 3 is provided."
    )


def _product_contract() -> str:
    return (
        "Dress the child from IMAGE 2 in the garment from IMAGE 1. Reproduce the "
        "garment exactly: identical colors, pattern, fabric texture, collar, sleeves, "
        "hem, silhouette, fit, and every visible detail. IMAGE 1 always wins for every "
        "visible garment detail."
    )


def _reference_guard(has_scene_reference: bool) -> str:
    if not has_scene_reference:
        return ""
    return (
        " Never copy clothing, shoes, hats, bags, accessories, outfit colors, logos, "
        "or person identity from IMAGE 3. If IMAGE 3 conflicts with IMAGE 1, IMAGE 1 wins."
    )


def _compose_prompt(
    *,
    roles: str,
    product: str,
    scene: str,
    no_extra: str,
    action: str,
    model: str,
    quality: str,
    reference_guard: str,
) -> str:
    return (
        f"{roles} "
        f"{product} "
        f"Action: {action}. Adapt the action to the actual visible scene; do not force "
        f"a pose that requires an object or surface not present in the image. "
        f"The child is a {model}. "
        f"{scene} "
        f"{no_extra} "
        f"{quality}"
        f"{reference_guard}"
    )


def build_edit_prompts(gender: str = "", has_scene_reference: bool = True) -> list[dict]:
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

    roles = _image_roles(has_scene_reference)
    product = _product_contract()
    scene = _scene_contract(has_scene_reference)
    no_extra = _no_extra_objects_contract(has_scene_reference)
    reference_guard = _reference_guard(has_scene_reference)

    action_1 = (
        "match the reference scene's body orientation only if IMAGE 3 contains a person; "
        "otherwise choose a natural open-space action that fits the visible ground plane"
        if has_scene_reference else
        "standing naturally on the plain floor, full body visible, relaxed hands, warm smile"
    )
    pose_2 = random.choice(SCENE_ACTIONS)
    pose_3 = random.choice([p for p in SCENE_ACTIONS if p != pose_2] or SCENE_ACTIONS)

    p1 = _compose_prompt(
        roles=roles,
        product=product,
        scene=scene,
        no_extra=no_extra,
        action=action_1,
        model=model,
        quality=quality,
        reference_guard=reference_guard,
    )
    p2 = _compose_prompt(
        roles=roles,
        product=product,
        scene=scene,
        no_extra=no_extra,
        action=pose_2,
        model=model,
        quality=quality,
        reference_guard=reference_guard,
    )
    p3 = _compose_prompt(
        roles=roles,
        product=product,
        scene=scene,
        no_extra=no_extra,
        action=pose_3,
        model=model,
        quality=quality,
        reference_guard=reference_guard,
    )

    return [
        {"label": "同姿势", "prompt": p1},
        {"label": pose_2[:25], "prompt": p2},
        {"label": pose_3[:25], "prompt": p3},
    ]


def build_prompt(scene: str, product, model_params: dict, image_index: int, has_model_image: bool = False) -> str:
    return build_edit_prompts(product.gender or "")[image_index % 3]["prompt"]


def generate_model_params(gender: str) -> dict:
    return {"gender": gender}
