"""LLM 分镜脚本生成 — 输入商品信息，输出分镜 JSON。"""
from __future__ import annotations

import logging
from typing import Optional

from services_v2 import qwen_chat

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """你是专业的童装短视频脚本策划。根据用户提供的商品信息和卖点，生成分镜脚本。

严格输出以下 JSON 格式，不要有任何额外文字：
{{
  "scenes": [
    {{
      "idx": 0,
      "duration_sec": 5,
      "scene_brief": "画面描述，告诉视频生成AI要拍什么场景（中文，20-50字）",
      "voiceover_text": "口播文案（5-15个字，简洁有力的卖货话术）"
    }}
  ]
}}

分镜节奏要求：
- 第1个分镜：款式整体展示（吸引注意）
- 中间分镜：突出核心卖点（如面料/做工/设计细节）
- 最后分镜：穿着效果或使用场景（引导购买）

scene_brief 写法：描述摄影机位、主体、道具、环境（给 AI 视频生成模型看的）
voiceover_text：口播人说的话，像直播话术，突出利益点"""


async def generate_storyboard(
    product_info: str,
    selling_points: str,
    n_scenes: int = 3,
    total_duration: int = 15,
) -> list[dict]:
    """生成分镜脚本，返回 scenes 列表。

    每项包含: idx, duration_sec, scene_brief, voiceover_text
    """
    per_scene = max(3, total_duration // n_scenes)
    user_content = (
        f"商品信息：{product_info}\n\n"
        f"主要卖点：{selling_points}\n\n"
        f"要求：生成 {n_scenes} 个分镜，每个分镜约 {per_scene} 秒，总时长约 {total_duration} 秒。"
    )
    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]
    try:
        result = await qwen_chat.chat_json(messages, temperature=0.7, max_tokens=1500)
        scenes = result.get("scenes") if isinstance(result, dict) else None
        if not isinstance(scenes, list) or not scenes:
            raise ValueError(f"LLM 返回格式异常: {result}")
        # 补全 idx，限制数量
        validated = []
        for i, s in enumerate(scenes[:n_scenes]):
            validated.append({
                "idx": i,
                "duration_sec": float(s.get("duration_sec") or per_scene),
                "scene_brief": str(s.get("scene_brief") or ""),
                "voiceover_text": str(s.get("voiceover_text") or ""),
            })
        logger.info("[script_generator] 生成 %d 个分镜", len(validated))
        return validated
    except Exception as e:
        logger.exception("[script_generator] 生成分镜失败: %s", e)
        raise
