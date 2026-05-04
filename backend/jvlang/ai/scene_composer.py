"""
场景合成 — Banana Pro 多模态图片生成。

试穿结果图 + 样板场景图 → 模特穿着我们的衣服出现在样板场景中。
通过 SiliconFlow API，API 格式：POST /v1/chat/completions。

移植自 xhs-automation/note/ai/scene-composer.js。
"""

import base64
import logging
import os
import random

try:
    from jvlang.ai.api_client import API_KEY, BASE_URL
except ImportError:
    from ai.api_client import API_KEY, BASE_URL

logger = logging.getLogger("ai.scene_composer")

# ── 动作库（避免露手姿势）────────────────────────────────────────────────────

_POSE_LIBRARY = [
    "站立微笑，双手自然放在身体两侧",
    "背手站立，侧身看向远方",
    "抱着一只小玩偶，低头看着它",
    "手提一个小草编包，自然走路",
    "双手背在身后，回头看镜头微笑",
    "坐在台阶上，双手放在膝盖上",
    "靠在墙边，侧身自然站立",
    "走路中回头，裙摆微微飘起",
    "蹲下看地上的花，手放在膝盖上",
    "手搭在栏杆上，看向远处",
    "抱着一束小花，自然站立",
    "单手拎着小包，另一手自然下垂",
    "坐在长椅上，双脚轻轻晃动",
    "转身回眸，衣服随动作自然摆动",
    "倚靠树干站立，微微歪头",
]


def pick_random_poses(count: int = 3) -> list[str]:
    """随机选取不重复的动作。"""
    available = list(_POSE_LIBRARY)
    random.shuffle(available)
    return available[:min(count, len(available))]


def build_pose_prompt(poses: list[str]) -> str:
    """根据动作列表构建场景合成 prompt 的一部分。"""
    pose_descriptions = "、".join(poses)
    return f"模特摆出以下姿势：{pose_descriptions}。每个姿势保持自然，不要刻意看镜头。"


async def compose_scene(
    tryon_path: str,
    ref_path: str,
    clothing_desc: str,
    poses: list[str] = None,
    output_path: str = None,
) -> str:
    """将试穿图中的人物放入参考场景。

    Args:
        tryon_path: 试穿结果图路径
        ref_path: 样板场景图路径
        clothing_desc: 衣服描述（用于提示词）
        poses: 动作列表
        output_path: 输出路径

    Returns:
        输出图片路径
    """
    if not API_KEY:
        raise RuntimeError("SILICONFLOW_API_KEY 未设置")

    poses = poses or pick_random_poses(1)
    pose_prompt = build_pose_prompt(poses)

    prompt = f"""You are a professional fashion photographer. Generate a NEW photorealistic image with the following requirements:

Reference Scene: Use the second image as the scene/environment reference.

Subject: A model wearing {clothing_desc}, with these poses: {pose_prompt}

Requirements:
- Place the model naturally into the scene
- The clothing ({clothing_desc}) fits naturally on the model's body
- Maintain photorealistic lighting, shadows, and fabric draping
- The scene should look like a naturally captured photograph
- No visible editing artifacts or AI generation tells
- The final result should look like a real outdoor fashion photo

Output a single high-quality image."""

    return await _call_image_api(prompt, tryon_path, ref_path, output_path)


async def batch_compose_scenes(
    tryon_path: str,
    ref_paths: list[str],
    clothing_desc: str,
    count: int = 3,
    output_dir: str = None,
) -> list[str]:
    """批量场景合成：同一试穿结果 + 多个参考场景。

    Args:
        tryon_path: 试穿结果图路径
        ref_paths: 参考场景图路径列表
        clothing_desc: 衣服描述
        count: 生成数量
        output_dir: 输出目录

    Returns:
        输出图片路径列表
    """
    if not ref_paths:
        raise ValueError("参考场景图列表为空")

    if output_dir is None:
        output_dir = os.path.dirname(tryon_path)
    os.makedirs(output_dir, exist_ok=True)

    poses = pick_random_poses(count)
    results = []

    for i in range(count):
        ref_path = ref_paths[i % len(ref_paths)]
        output_path = os.path.join(output_dir, f"scene_{i+1}.jpg")

        try:
            result = await compose_scene(
                tryon_path=tryon_path,
                ref_path=ref_path,
                clothing_desc=clothing_desc,
                poses=[poses[i]],
                output_path=output_path,
            )
            results.append(result)
            logger.info(f"场景合成 {i+1}/{count}: {result}")
        except Exception as e:
            logger.error(f"场景合成 {i+1} 失败: {e}")

    return results


async def _call_image_api(
    prompt: str,
    image1_path: str,
    image2_path: str,
    output_path: str = None,
) -> str:
    """调用 Banana Pro API 生成图片。"""
    import urllib.request
    import json

    # 读取并编码图片
    with open(image1_path, "rb") as f:
        img1_b64 = base64.b64encode(f.read()).decode("utf-8")
    with open(image2_path, "rb") as f:
        img2_b64 = base64.b64encode(f.read()).decode("utf-8")

    body = json.dumps({
        "model": "[官逆C]Nano banana pro(大香蕉)",
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img1_b64}"}},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img2_b64}"}},
            ],
        }],
        "temperature": 0.3,
        "max_tokens": 4096,
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{BASE_URL}/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {API_KEY}",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        content = data["choices"][0]["message"].get("content", "")
        if not content:
            raise ValueError("API 返回空内容")

        img_b64 = content
        if "base64," in content:
            img_b64 = content.split("base64,", 1)[1]
        elif content.startswith("data:"):
            img_b64 = content.split(",", 1)[1]

        if output_path is None:
            output_path = os.path.join(os.path.dirname(image1_path), "scene_result.jpg")

        img_data = base64.b64decode(img_b64)
        with open(output_path, "wb") as f:
            f.write(img_data)

        return output_path

    except Exception as e:
        logger.error(f"场景合成 API 调用失败: {e}")
        raise
