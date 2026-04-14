import hashlib
import hmac
import json
import random
import asyncio
import time
import uuid
import os
from datetime import datetime, timezone

import httpx


VOLC_HOST = "visual.volcengineapi.com"
VOLC_REGION = "cn-north-1"
VOLC_SERVICE = "cv"
REQ_KEY = "jimeng_seedream46_cvtob"

# ── 互动风格库 ──────────────────────────────────────────────────────────────
# Google Gemini 最佳实践：用叙事性描述代替关键词堆砌，
# 描述具体的动作场景而非抽象形容词
# 全部使用英文以获得最佳生成效果
# 去掉死板的立正姿势，保留自然活泼的动作

# 通用动作（适用于所有服装类别）
UNIVERSAL_POSES = [
    "standing naturally with one hand lightly touching her hair, the other hand relaxed at her side, with a gentle smile like posing for a magazine cover",
    "leaning back against the wall casually, hands naturally placed in front, head slightly tilted toward the camera with a sweet expression",
    "walking and turning back to look at the camera mid-stride, with light and natural steps, like the moment when called by the photographer",
    "standing with both hands behind her back playfully, slightly on tiptoes, head tilted with a bright smile",
    "standing with one hand gently resting on her waist, the other hand naturally hanging down, expression sweet and confident",
    "standing with one hand lightly touching her chin thoughtfully, head tilted with a happy smile, the other hand at her side",
    "lifting one foot slightly in a light jumping pose, both hands naturally open to maintain balance, expression lively and cheerful",
    "standing sideways with one hand gently touching her hair, the other hand naturally hanging down, looking back at the camera over her shoulder",
    "both hands gently folded across her chest, body leaning slightly forward, expression gentle and sweet",
    "one hand making a heart gesture in front of her chest, the other hand naturally hanging down, expression playful and cute",
    "crouching down in a cute pose, both hands on her knees, looking up at the camera with a bright smile",
    "standing with one hand waving hello to the camera, the other hand at her side, expression cheerful and welcoming",
    "standing with both hands gently clasped in front, body slightly turned to show the side profile, expression calm and elegant",
    "one hand pointing upward playfully as if discovering something exciting, the other hand at her side, expression surprised and delighted",
    "standing with arms spread wide open as if ready for a hug, expression warm and inviting",
    "one hand gently touching her ear as if listening, head tilted, expression curious and attentive",
    "standing with one leg crossed over the other, both hands relaxed at sides, expression confident and relaxed",
    "both hands on hips in a playful superhero pose, chin slightly raised, expression bold and confident",
    "one hand shielding eyes as if looking into the distance, the other hand at her side, expression adventurous",
    "standing with one hand gently touching her shoulder, the other hand hanging naturally, expression shy and sweet",
    "both hands making peace signs near her face, expression cheerful and energetic",
    "one hand gently placed on her chest, the other hand at her side, expression sincere and heartfelt",
    "standing with one hand reaching out toward the camera as if inviting someone, expression friendly and warm",
    "both hands clasped together in front as if making a wish, eyes closed with a gentle smile",
]

# 裙装专属动作（仅适用于连衣裙）
DRESS_EXCLUSIVE_POSES = [
    "standing with feet slightly crossed, one hand gently holding a corner of her skirt, expression playful and cute",
    "turning around with the skirt or hem naturally flowing, expression surprised and delighted, caught mid-spin",
    "both hands gently pulling the hem of the skirt to show garment details, expression proud and happy, like showing off a new outfit",
    "one hand lightly lifting the side of the skirt as if doing a curtsy, the other hand at her side, expression graceful and polite",
]


def pick_random_style(clothing_category: str = "tops") -> str:
    """
    根据服装类别随机选择合适的动作。
    
    Args:
        clothing_category: 服装类别 (tops, bottoms, suits, loungewear, dresses)
    
    Returns:
        动作描述字符串
    """
    # 连衣裙可以使用所有动作
    if clothing_category == "dresses":
        all_poses = UNIVERSAL_POSES + DRESS_EXCLUSIVE_POSES
        return random.choice(all_poses)
    else:
        # 其他类别只使用通用动作
        return random.choice(UNIVERSAL_POSES)


def build_prompt(clothing_desc: str, style_desc: str) -> str:
    """SKU 模特上身图提示词：单人电商场景图。

    支持两种模式：
    - 2图模式：Image 1 = 试穿结果, Image 2 = 背景
    - 3图模式：Image 1 = 模特原始照片(面部锚点), Image 2 = 试穿结果, Image 3 = 背景
    调用方根据是否传入 model_image_url 决定传几张图。
    prompt 使用3图模式编写，2图模式下 Image 1 就是试穿结果本身。
    """
    return (
        f"Create a professional children's fashion e-commerce photo with a SQUARE 1:1 aspect ratio. "
        f"You are given reference images:\n"
        f"- Image 1: The MODEL's original face photo — this is the FACE ANCHOR. "
        f"The generated girl's face MUST match this photo exactly.\n"
        f"- Image 2: The try-on result showing the model wearing the garment.\n"
        f"- Image 3: The background scene to place the girl into.\n\n"
        f"Place the girl naturally into the scene from Image 3, "
        f"as if she was photographed on location. "
        f"She is {style_desc}.\n\n"

        f"FACE IDENTITY — THE #1 PRIORITY:\n"
        f"The girl's face MUST be copied from Image 1 — same face shape, same eyes, "
        f"same nose bridge, same lip shape, same chin, same eyebrows. "
        f"This is the SAME child across ALL generated images — she must be recognizable as the same person. "
        f"She is a Chinese little girl with East Asian facial features, straight black hair, "
        f"and warm ivory skin tone. "
        f"Do NOT change her ethnicity. Do NOT give her Western/European features. "
        f"ONLY the facial EXPRESSION may change (smile, grin, laugh) — "
        f"the underlying facial STRUCTURE must remain UNCHANGED. "
        f"Think of it as the same child showing a different emotion, NOT a different child.\n\n"

        f"CLOTHING PRESERVATION — #1 ABSOLUTE PRIORITY (ABOVE ALL ELSE):\n"
        f"The {clothing_desc} she wears must be an EXACT DUPLICATE — a PHOTOCOPY — from Image 2. "
        f"Image 2 is the ONLY truth source for the garment. "
        f"You are NOT designing clothing. You are COPYING clothing pixel-by-pixel from Image 2.\n"
        f"ANY deviation from Image 2's garment is a CRITICAL ERROR. "
        f"The garment in the output must be INDISTINGUISHABLE from Image 2 when compared side by side.\n\n"
        f"MANDATORY clothing details to copy EXACTLY (zero tolerance for changes):\n"
        f"- COLOR: Exact same hue, saturation, brightness. A pink stays the exact same pink. No color shifting.\n"
        f"- PATTERN/PRINT: If Image 2 shows stripes, output stripes. If plaid, output plaid. "
        f"If a cartoon character print, reproduce that EXACT character. If text/lettering, reproduce EXACT text. "
        f"Do NOT substitute any pattern with a different one. Do NOT simplify complex prints.\n"
        f"- FABRIC TEXTURE: Same material appearance — cotton looks like cotton, satin like satin, denim like denim.\n"
        f"- COLLAR: Exact same collar shape (round, V-neck, Peter Pan, mandarin, hood, etc.)\n"
        f"- SLEEVES: Exact same length (short/long/3-quarter), cuff style, shoulder seam position.\n"
        f"- CLOSURES: Same buttons (exact count, color, size, spacing), zippers, snaps — all in same positions.\n"
        f"- POCKETS: Same number, shape, position, and pocket flap style.\n"
        f"- HEMLINE: Same length, same shape (straight, curved, asymmetric). "
        f"If Image 2 shows pants ending at the ankle, output pants ending at the ankle. "
        f"If shorts end mid-thigh, output shorts ending mid-thigh. EXACT length match required.\n"
        f"- DECORATIONS: Same embroidery, appliqué, lace trim, ribbons, bows, ruffles, sequins.\n"
        f"- GARMENT SILHOUETTE: Same overall shape — fitted stays fitted, loose stays loose, A-line stays A-line.\n\n"
        f"STRICTLY FORBIDDEN (doing any of these is an unacceptable error):\n"
        f"- Adding ANY element not in Image 2 (no extra pockets, no extra buttons, no added patterns)\n"
        f"- Removing ANY element from Image 2 (no missing pockets, buttons, prints, decorations)\n"
        f"- Changing colors even slightly (no pink→red, no blue→purple, no white→cream)\n"
        f"- Replacing a specific print with a generic pattern\n"
        f"- Simplifying complex designs into simpler ones\n"
        f"- 'Improving' or 'stylizing' the clothing design\n"
        f"- Altering the garment silhouette or proportions\n"
        f"- Changing the garment length (pants/shorts/skirt length must match Image 2 exactly)\n\n"

        f"BACKGROUND / SCENE PRESERVATION — CRITICAL:\n"
        f"Reproduce the EXACT background from Image 3 with NO modifications. "
        f"Do NOT add any objects, props, furniture, toys, plants, decorations, or items "
        f"that are NOT visible in Image 3. "
        f"Do NOT remove any objects that ARE in Image 3. "
        f"The scene must be a FAITHFUL reproduction of Image 3's environment — "
        f"same walls, floor, lighting fixtures, and spatial layout. "
        f"If Image 3 shows an empty room, the output must show an empty room. "
        f"NEVER hallucinate or invent background elements.\n\n"

        f"FOOTWEAR — MANDATORY PRESERVATION:\n"
        f"The girl MUST be wearing the EXACT SAME shoes as shown in Image 1 (the model reference photo). "
        f"Copy the shoe style, color, and design from Image 1 precisely. "
        f"If Image 1 shows white sneakers, use white sneakers. "
        f"If Image 1 shows Mary Jane shoes, use Mary Jane shoes. "
        f"NEVER change the shoe style or color from what is shown in Image 1. "
        f"NEVER show bare feet or socks only. "
        f"The shoes must match Image 1 exactly.\n\n"

        f"Composition: SQUARE 1:1 format, full-body shot captured with an 85mm portrait lens, "
        f"the girl is the dominant subject filling most of the frame. "
        f"Her feet are planted firmly on the ground with a natural shadow beneath. "
        f"The scene lighting wraps around her naturally, matching the environment's light direction.\n\n"

        f"Style: photorealistic children's fashion editorial, "
        f"warm natural lighting, shallow depth of field on the background, "
        f"sharp focus on the girl and her clothing details. "
        f"Commercial e-commerce quality suitable for Taobao or Douyin product listing."
    )


def build_main_prompt(clothing_desc: str, num_people: int, arrangement: str, poses: list[str]) -> str:
    """主图提示词：多人合集电商主图，保留参考场景背景。

    遵循 Gemini 最佳实践：
    - 先描述场景保留需求，再描述人物
    - 用具体摄影参数代替"8K超高清"等泛泛修饰
    - 结构化但叙事性的描述
    
    Args:
        clothing_desc: 服装描述
        num_people: 人数
        arrangement: 排列方式
        poses: 每个人的动作描述列表
    """
    # 构建每个人的动作描述
    pose_descriptions = []
    for i, pose in enumerate(poses[:num_people], 1):
        pose_descriptions.append(f"Girl {i}: {pose}")
    poses_text = "\n".join(pose_descriptions)
    
    return (
        f"Using the two provided reference images, create a professional children's fashion hero image "
        f"for an e-commerce product listing. OUTPUT MUST BE SQUARE 1:1 ASPECT RATIO.\n\n"

        f"Scene: Preserve the exact environment from Image 2 — keep the same walls, floor, props, "
        f"furniture, and spatial layout. Match the original scene's lighting direction, color temperature, "
        f"and ambient atmosphere. The background must remain unchanged.\n\n"

        f"BACKGROUND FIDELITY — CRITICAL:\n"
        f"Do NOT add ANY objects, props, furniture, toys, plants, flowers, balloons, bags, "
        f"decorations, or items that are NOT visible in Image 2. "
        f"Do NOT remove any objects that ARE in Image 2. "
        f"The scene must be a FAITHFUL, EXACT reproduction of Image 2's environment. "
        f"If Image 2 shows a plain wall with no decorations, the output must show a plain wall with no decorations. "
        f"NEVER hallucinate, invent, or imagine background elements that do not exist in Image 2.\n\n"

        f"Models: Place {num_people} adorable Chinese little girls naturally within this preserved scene. "
        f"ALL girls MUST be Chinese with East Asian facial features, straight black hair, "
        f"and warm ivory skin tone — matching the ethnicity of the girl in Image 1. "
        f"Every girl's face must be recognizably CONSISTENT with the reference — same face shape, "
        f"same eyes, same nose, same mouth proportions. "
        f"ONLY the facial EXPRESSION may change (smile, grin, laugh) — "
        f"the underlying facial STRUCTURE (bone structure, eye shape, nose bridge, lip shape) must remain UNCHANGED. "
        f"Think of it as the same child showing a different emotion, NOT a different child. "
        f"Do NOT generate Western/European-looking children. "
        f"Each girl wears the same style {clothing_desc} as shown in Image 1, but in different colors "
        f"(such as pink, sky blue, cream white, soft yellow, lavender). "
        f"The girls are {arrangement}.\n\n"

        f"POSES AND ACTIONS — MANDATORY:\n"
        f"Each girl must have a DISTINCT, LIVELY pose. NO standing stiffly or rigidly. "
        f"Use these specific poses for each girl:\n"
        f"{poses_text}\n\n"

        f"Clothing requirements: Every garment must be fully visible without obstruction — "
        f"arms hang naturally at the sides, hands are not covering the clothing. "
        f"Each outfit's design details, pattern, and fabric texture must be crisp and clearly distinguishable.\n\n"

        f"FOOTWEAR — MANDATORY PRESERVATION:\n"
        f"Every girl MUST be wearing the EXACT SAME shoes as shown in Image 1 (the model reference photo). "
        f"Copy the shoe style, color, and design from Image 1 precisely for ALL girls. "
        f"If Image 1 shows white sneakers, ALL girls wear white sneakers. "
        f"If Image 1 shows Mary Jane shoes, ALL girls wear Mary Jane shoes. "
        f"NEVER change the shoe style or color from what is shown in Image 1. "
        f"NEVER show bare feet or socks only. Shoes must be clearly visible on every girl.\n\n"

        f"STRICTLY FORBIDDEN:\n"
        f"- Adding ANY props the girls are NOT holding in the reference images "
        f"(no bags, no toys, no balloons, no flowers, no umbrellas, no books)\n"
        f"- Adding ANY background objects not in Image 2 "
        f"(no extra furniture, no plants, no wall decorations, no rugs, no lamps)\n"
        f"- Inventing or hallucinating any element not present in the reference images\n"
        f"- The girls' hands should be EMPTY unless a reference image shows them holding something\n"
        f"- Standing stiffly like taking ID photos — every girl must have a natural, lively pose\n\n"

        f"Integration: Each girl has a realistic cast shadow on the ground matching the scene's light source. "
        f"Skin tones reflect the ambient environment color. "
        f"Edges between the girls and the background are seamless and natural.\n\n"

        f"Photography style: SQUARE 1:1 format, shot with a 35mm wide-angle lens at f/4 for environmental context, "
        f"professional children's fashion advertising campaign quality, "
        f"balanced composition suitable for a main product listing hero image."
    )


def build_white_bg_prompt(clothing_desc: str) -> str:
    """白底图提示词：棚拍电商白底图。

    遵循 Gemini 最佳实践：
    - 用专业摄影术语代替"8K超高清"等泛泛描述
    - 对背景用语义否定（描述想要的纯白环境）而非列举不要的东西
    - 明确指定意图（电商产品图）
    """
    return (
        f"A professional studio e-commerce product photograph of the Chinese little girl from Image 1, "
        f"wearing the exact same {clothing_desc} with every detail preserved — "
        f"same pattern, color, fabric texture, collar, buttons, embroidery, and hemline.\n\n"

        f"IDENTITY PRESERVATION:\n"
        f"The girl MUST remain a Chinese little girl with East Asian facial features, straight black hair, "
        f"and warm ivory skin tone — exactly as she appears in Image 1. "
        f"Her face, hairstyle, skin tone, and body proportions must be IDENTICAL to the reference. "
        f"ONLY the facial EXPRESSION may change — the underlying facial STRUCTURE stays UNCHANGED. "
        f"Do NOT change her ethnicity.\n\n"

        f"Setting: A pristine white photography studio with pure white seamless backdrop (RGB 255,255,255). "
        f"The only non-white element in the entire frame is the girl herself "
        f"and a very subtle, soft natural shadow beneath her feet.\n\n"

        f"FOOTWEAR — MANDATORY:\n"
        f"The girl MUST be wearing shoes. She should wear cute, age-appropriate children's shoes "
        f"(such as white sneakers, Mary Jane shoes, canvas shoes, or small leather shoes) "
        f"that match the style of her outfit. "
        f"NEVER show bare feet or socks only. Shoes must be clearly visible.\n\n"

        f"Lighting: Three-point softbox studio setup creating soft, even, diffused illumination. "
        f"High-key lighting that wraps around the subject, eliminating harsh directional shadows. "
        f"The light is warm and flattering on the skin.\n\n"

        f"Composition: SQUARE 1:1 aspect ratio. Full-body shot from head to toe, the girl stands in a natural, confident pose "
        f"like a professional child model during a catalog photoshoot. "
        f"Shot with an 85mm lens at f/5.6 for sharp focus across the entire outfit.\n\n"

        f"Quality standard: Clean edges around the subject with no halo artifacts or color fringing. "
        f"Comparable to ZARA Kids or H&M Kids official website product photography. "
        f"Suitable for Taobao Tmall main product listing image."
    )


# 主图排列方式库（叙事性描述，帮助 AI 理解空间关系）
MAIN_ARRANGEMENTS = [
    "arranged in a gentle arc from left to right, with the center girl standing slightly forward and the others staggered behind, creating natural depth",
    "standing in a V-formation with one girl confidently in front and the others flanking her from behind, like a girl band photoshoot",
    "lined up side by side from left to right, spaced evenly with slight height variation, arms occasionally touching, like best friends posing together",
    "in a triangular composition with one girl seated on a low prop in front and two standing behind her on either side",
    "arranged along a gentle diagonal from lower-left to upper-right, the nearest girl larger in frame and the farthest smaller, creating cinematic depth of field",
    "grouped casually — two girls standing close together on the left whispering, one girl on the right striking a playful pose, creating visual contrast",
    "standing close together in the center, some linking arms or leaning on each other's shoulders, radiating warmth and friendship",
]


def pick_random_arrangement() -> str:
    return random.choice(MAIN_ARRANGEMENTS)


# ── 火山引擎 HMAC-SHA256 签名 ────────────────────────────────────────────────


def _sha256_hex(data: str | bytes) -> str:
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()


def _hmac_sha256(key: bytes, data: str) -> bytes:
    return hmac.new(key, data.encode(), hashlib.sha256).digest()


def _get_signing_key(secret_key: str, date_stamp: str) -> bytes:
    k_date = _hmac_sha256(secret_key.encode(), date_stamp)
    k_region = _hmac_sha256(k_date, VOLC_REGION)
    k_service = _hmac_sha256(k_region, VOLC_SERVICE)
    return _hmac_sha256(k_service, "request")


def _sign_request(
    access_key: str,
    secret_key: str,
    method: str,
    query_string: str,
    body: str,
) -> dict:
    now = datetime.now(timezone.utc)
    x_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = x_date[:8]

    content_sha256 = _sha256_hex(body)

    canonical_headers = (
        f"content-type:application/json\n"
        f"host:{VOLC_HOST}\n"
        f"x-content-sha256:{content_sha256}\n"
        f"x-date:{x_date}\n"
    )
    signed_headers = "content-type;host;x-content-sha256;x-date"

    canonical_request = "\n".join([
        method, "/", query_string, canonical_headers, signed_headers, content_sha256
    ])

    credential_scope = f"{date_stamp}/{VOLC_REGION}/{VOLC_SERVICE}/request"

    string_to_sign = "\n".join([
        "HMAC-SHA256", x_date, credential_scope, _sha256_hex(canonical_request)
    ])

    signing_key = _get_signing_key(secret_key, date_stamp)
    signature = hmac.new(signing_key, string_to_sign.encode(), hashlib.sha256).hexdigest()

    authorization = (
        f"HMAC-SHA256 Credential={access_key}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, "
        f"Signature={signature}"
    )

    return {
        "url": f"https://{VOLC_HOST}/?{query_string}",
        "headers": {
            "Content-Type": "application/json",
            "Host": VOLC_HOST,
            "X-Date": x_date,
            "X-Content-Sha256": content_sha256,
            "Authorization": authorization,
        },
    }


# ── 即梦 API ─────────────────────────────────────────────────────────────────


class JimengService:
    def __init__(self, access_key: str, secret_key: str):
        self.access_key = access_key
        self.secret_key = secret_key
        self.client = httpx.AsyncClient(timeout=180.0)

    async def submit_task(
        self,
        prompt: str,
        images_b64: list[str],
        width: int = 2496,
        height: int = 3328,
        scale: int = 35,
    ) -> str:
        body = json.dumps({
            "req_key": REQ_KEY,
            "prompt": prompt,
            "binary_data_base64": images_b64,
            "image_urls": [],
            "width": width,
            "height": height,
            "scale": scale,
            "force_single": True,
        })

        query_string = "Action=CVSync2AsyncSubmitTask&Version=2022-08-31"
        signed = _sign_request(
            self.access_key, self.secret_key, "POST", query_string, body
        )

        resp = await self.client.post(
            signed["url"], headers=signed["headers"], content=body
        )

        data = resp.json()
        if resp.status_code != 200 or data.get("code") != 10000:
            raise RuntimeError(
                f"即梦API提交失败: {data.get('message', resp.text)} (code={data.get('code')})"
            )

        return data["data"]["task_id"]

    async def query_task(self, task_id: str) -> dict:
        body = json.dumps({
            "req_key": REQ_KEY,
            "task_id": task_id,
            "req_json": json.dumps({"return_url": True}),
        })

        query_string = "Action=CVSync2AsyncGetResult&Version=2022-08-31"
        signed = _sign_request(
            self.access_key, self.secret_key, "POST", query_string, body
        )

        resp = await self.client.post(
            signed["url"], headers=signed["headers"], content=body
        )

        data = resp.json()
        if resp.status_code != 200 or data.get("code") != 10000:
            raise RuntimeError(
                f"即梦API查询失败: {data.get('message', resp.text)} (code={data.get('code')})"
            )

        return data["data"]

    async def wait_for_result(
        self, task_id: str, timeout_s: int = 180, interval_s: int = 5
    ) -> list[str]:
        deadline = time.time() + timeout_s

        while time.time() < deadline:
            result = await self.query_task(task_id)

            if result.get("status") == "done":
                if result.get("image_urls"):
                    return result["image_urls"]
                if result.get("binary_data_base64"):
                    return result["binary_data_base64"]
                raise RuntimeError("即梦任务完成但无图片结果")

            if result.get("status") in ("not_found", "expired", "failed"):
                raise RuntimeError(f"即梦任务状态异常: {result.get('status')} - {result.get('message', '')}")

            await asyncio.sleep(interval_s)

        raise TimeoutError(f"即梦生图超时（{timeout_s}s）")

    async def compose_scene(
        self,
        tryon_b64: str,
        ref_b64: str,
        prompt: str,
        width: int = 2496,
        height: int = 3328,
        scale: int = 35,
    ) -> str:
        """Submit scene composition and wait for result. Returns first result URL."""
        task_id = await self.submit_task(
            prompt=prompt,
            images_b64=[tryon_b64, ref_b64],
            width=width,
            height=height,
            scale=scale,
        )

        results = await self.wait_for_result(task_id)
        return results[0]

    async def close(self):
        await self.client.aclose()
