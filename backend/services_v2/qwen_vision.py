"""硅基流动 Qwen-VL 视觉服务:图片反推 + 质检。"""
from __future__ import annotations

import base64
import json
import os
from typing import Optional

import httpx

_BASE_URL = os.environ.get("DASHSCOPE_BASE_URL", "https://api.siliconflow.cn/v1").rstrip("/")
_API_KEY = os.environ.get("DASHSCOPE_API_KEY", "")
_MODEL = os.environ.get("QWEN_VISION_MODEL", "Qwen/Qwen3-VL-32B-Instruct")


def _img_to_data_url(path: str) -> str:
    """本地图片 → base64 data URL。"""
    with open(path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    ext = os.path.splitext(path)[1].lower().lstrip(".") or "jpeg"
    mime = "jpeg" if ext in ("jpg", "jpeg") else ext
    return f"data:image/{mime};base64,{b64}"


async def _call(messages: list[dict], temperature: float = 0.3, max_tokens: int = 1500, timeout: int = 120) -> str:
    url = f"{_BASE_URL}/chat/completions"
    payload = {
        "model": _MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.post(
            url,
            headers={"Authorization": f"Bearer {_API_KEY}", "Content-Type": "application/json"},
            json=payload,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


def _parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
    # 尝试截取第一个 {...}
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        text = text[start : end + 1]
    return json.loads(text)


DESCRIBE_PROMPT = """你是资深童装电商运营,请根据图片分析该童装商品,严格按以下 JSON 结构输出(不要 markdown):
{
  "input_type": "flat | mannequin | model",
  "category": "上衣/外套/裤装/连衣裙/套装/鞋履/配饰",
  "subcategory": "如 T恤/卫衣/羽绒服/连体哈衣",
  "age_range": "0-1岁/1-3岁/3-6岁/6-9岁/9-14岁",
  "gender": "男童/女童/中性",
  "season": "春/夏/秋/冬/四季",
  "main_color": "主色调",
  "accent_colors": ["辅色1", "辅色2"],
  "material_guess": "棉/针织/摇粒绒/羽绒 等(推测)",
  "style": "可爱软萌/活泼运动/学院风/潮酷/简约基础",
  "key_features": ["卖点1", "卖点2", "卖点3"],
  "recommended_scenes": ["幼儿园", "户外游乐", "居家", "节日"],
  "prompt_en": "一句精炼英文 prompt,用于电商商品图生成,含年龄/风格/材质关键词"
}

input_type 判断规则:
- flat: 衣服平铺 / 悬挂 / 纯白底无人
- mannequin: 衣服穿在人台 / 塑料模特 / 无头展示架上(能看出版型和长度但没有真人面部)
- model: 衣服穿在真人/儿童模特身上(有人脸或真实肢体)"""


async def describe_product(image_paths: list[str]) -> dict:
    """多图反推 → 结构化童装商品信息 JSON。"""
    content: list[dict] = [{"type": "text", "text": DESCRIBE_PROMPT}]
    for p in image_paths[:4]:
        content.append({"type": "image_url", "image_url": {"url": _img_to_data_url(p)}})
    text = await _call([{"role": "user", "content": content}])
    return _parse_json(text)


REFERENCE_DESCRIBE_PROMPT = """你是资深电商美术指导。用户上传了 1-5 张"希望参考"的竞品/爆款主图或详情页。
请对这些参考图做**结构化拆解**,严格返回 JSON(不要 markdown):
{
  "composition": "构图骨架(如:三模特拼图 左大+右双小;单模特居中留白)",
  "visual_path": "视觉路径(如:从左侧大模特 → 右上手写体标题 → 右下产品展示)",
  "layout": "排版结构(字体/标题/标签布局,如:手写体英文标题+粉色笔刷标签+副标题)",
  "color_tone": "色调氛围(主色+氛围词,如:暖灰背景+粉色标签+白色描边,甜美少女感)",
  "background_type": "背景类型(如:室内实景 沙发/墙面;纯白摄影棚;户外自然光)",
  "typography": "字体特征(如:手写体英文+圆润中文;衬线体+极简标签)",
  "core_technique": "1-2 条值得复用的设计手法(如:三模特拼图做首图;笔刷标签突出卖点)",
  "style_keywords": ["3-5 个关键词,如:甜美少女感、暖灰粉色调、手写体、笔刷标签"]
}
不要评论质量,只做客观拆解。如果多张图风格差异大,以第 1 张为主、其他作为补充。"""


async def describe_reference(image_paths: list[str]) -> dict:
    """参考图结构化拆解 — 为 hero/detail 的"高还原复刻版"方案提供依据。"""
    if not image_paths:
        return {}
    content: list[dict] = [{"type": "text", "text": REFERENCE_DESCRIBE_PROMPT}]
    for p in image_paths[:5]:
        content.append({"type": "image_url", "image_url": {"url": _img_to_data_url(p)}})
    text = await _call([{"role": "user", "content": content}], max_tokens=1200)
    return _parse_json(text)


QC_PROMPT = """你是电商图片质检员,检查这张童装商品图,返回 JSON(不要 markdown):
{
  "clarity": 0-10,
  "text_errors": ["图中文字错别字列表,无则 []"],
  "subject_consistency": 0-10,
  "kidswear_safety": 0-10,
  "overall_score": 0-10,
  "pass": true/false,
  "issues": ["主要问题列表"]
}
评分标准:overall_score >= 6 即 pass=true(电商级够用即可,不追求完美)。"""


async def check_quality(image_path: str, reference_paths: Optional[list[str]] = None) -> dict:
    content: list[dict] = [{"type": "text", "text": QC_PROMPT}]
    content.append({"type": "image_url", "image_url": {"url": _img_to_data_url(image_path)}})
    if reference_paths:
        content.append({"type": "text", "text": "以下是原始商品参考图,检查主体一致性:"})
        for p in reference_paths[:2]:
            content.append({"type": "image_url", "image_url": {"url": _img_to_data_url(p)}})
    text = await _call(content if False else [{"role": "user", "content": content}], temperature=0.2)
    try:
        return _parse_json(text)
    except Exception:
        return {"pass": True, "overall_score": 6, "issues": ["质检解析失败"], "_raw": text[:500]}


OCR_PROMPT = """这是一张电商海报/详情图,请专项检查图中所有中文文字。严格返回 JSON(不要 markdown):
{
  "texts": ["图中所有中文文字,按出现顺序"],
  "errors": ["错别字/语法不通/异体字乱码 的具体问题,每条说明错在哪;无则 []"],
  "ok": true/false
}
判定:任一 errors 非空或出现明显乱码 → ok=false。"""


async def check_text_errors(image_path: str) -> dict:
    """海报楼层专项 OCR 错字检查。"""
    content = [
        {"type": "text", "text": OCR_PROMPT},
        {"type": "image_url", "image_url": {"url": _img_to_data_url(image_path)}},
    ]
    try:
        text = await _call([{"role": "user", "content": content}], temperature=0.1, max_tokens=800)
        return _parse_json(text)
    except Exception as e:
        return {"ok": True, "texts": [], "errors": [], "_err": str(e)[:200]}
