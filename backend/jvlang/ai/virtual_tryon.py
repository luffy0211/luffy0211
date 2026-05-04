"""
AI 虚拟试穿 — Banana Pro 多模态图片生成。

白底衣服图 + 模特底图 → 模特穿衣图。
通过 SiliconFlow API（OpenAI 兼容格式），图片以 base64 返回。

移植自 xhs-automation/note/ai/virtual-tryon.js。
"""

import base64
import logging
import os

try:
    from jvlang.ai.api_client import API_KEY, BASE_URL
except ImportError:
    from ai.api_client import API_KEY, BASE_URL

logger = logging.getLogger("ai.virtual_tryon")

_TRYON_PROMPT = """You are a professional fashion image editor. I will provide two images:
1. First image: A white-background product photo of a garment (clothing item)
2. Second image: A model/person photo

Your task: Generate a NEW photorealistic image of the model wearing the garment from the first image.
Requirements:
- Keep the model's face, body shape, pose, and background exactly the same
- Replace the model's clothing with the garment from the first image
- Ensure the garment fits naturally on the model's body
- Maintain realistic lighting, shadows, and fabric draping
- The result should look like a real photograph, not a composite
- Output a single high-quality image"""


async def try_on_clothing(garment_path: str, model_path: str, output_path: str = None) -> str:
    """AI 虚拟试穿：将衣服"穿"到模特身上。

    Args:
        garment_path: 白底衣服图路径
        model_path: 模特底图路径
        output_path: 输出路径（不传则自动生成）

    Returns:
        输出图片路径
    """
    if not API_KEY:
        raise RuntimeError("SILICONFLOW_API_KEY 未设置")

    if not os.path.exists(garment_path):
        raise FileNotFoundError(f"衣服图不存在: {garment_path}")
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"模特图不存在: {model_path}")

    import urllib.request
    import json

    # 读取并编码图片
    with open(garment_path, "rb") as f:
        garment_b64 = base64.b64encode(f.read()).decode("utf-8")
    with open(model_path, "rb") as f:
        model_b64 = base64.b64encode(f.read()).decode("utf-8")

    body = json.dumps({
        "model": "[官逆C]Nano banana pro(大香蕉)",
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": _TRYON_PROMPT},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{garment_b64}"}},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{model_b64}"}},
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

        # 尝试从 content 中提取 base64 图片
        # Banana Pro 可能返回 data URL 或直接 base64
        img_b64 = content
        if "base64," in content:
            img_b64 = content.split("base64,", 1)[1]
        elif content.startswith("data:"):
            img_b64 = content.split(",", 1)[1]

        # 保存图片
        if output_path is None:
            output_dir = os.path.join(os.path.dirname(garment_path), "tryon_results")
            os.makedirs(output_dir, exist_ok=True)
            output_path = os.path.join(output_dir, f"tryon_{os.path.basename(garment_path)}")

        img_data = base64.b64decode(img_b64)
        with open(output_path, "wb") as f:
            f.write(img_data)

        logger.info(f"试穿图已生成: {output_path}")
        return output_path

    except Exception as e:
        logger.error(f"虚拟试穿失败: {e}")
        raise
