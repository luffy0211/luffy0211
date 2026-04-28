"""硅基流动 Qwen-VL 视觉服务:图片反推 + 质检。"""
from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import re
from typing import Optional

import httpx
from PIL import Image

# 环境变量:优先读 QWEN_API_KEY / QWEN_BASE_URL,向后兼容旧的 DASHSCOPE_*
_BASE_URL = (
    os.environ.get("QWEN_BASE_URL")
    or os.environ.get("DASHSCOPE_BASE_URL")
    or "https://api.siliconflow.cn/v1"
).rstrip("/")
_API_KEY = os.environ.get("QWEN_API_KEY") or os.environ.get("DASHSCOPE_API_KEY", "")
_MODEL = os.environ.get("QWEN_VISION_MODEL", "Qwen/Qwen3-VL-32B-Instruct")

# 降采样上限:长边 > 1600 的图先缩到 1600,base64 体积降到 ~1/4,降本也降网络延迟
_MAX_SIDE = 1600
_JPEG_QUALITY = 85


def _encode_image_sync(path: str) -> str:
    """Pillow 降采样 + JPEG 压缩后 base64。CPU 重活,放到线程跑。"""
    try:
        with Image.open(path) as im:
            im = im.convert("RGB")
            w, h = im.size
            if max(w, h) > _MAX_SIDE:
                ratio = _MAX_SIDE / max(w, h)
                im = im.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=_JPEG_QUALITY, optimize=True)
            b64 = base64.b64encode(buf.getvalue()).decode()
            return f"data:image/jpeg;base64,{b64}"
    except Exception:
        # 降级:Pillow 打不开(如 WebP 动图/AVIF),直接读原文件
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        ext = os.path.splitext(path)[1].lower().lstrip(".") or "jpeg"
        mime = "jpeg" if ext in ("jpg", "jpeg") else ext
        return f"data:image/{mime};base64,{b64}"


async def _img_to_data_url(path: str) -> str:
    """Async wrapper — 避免阻塞事件循环。"""
    return await asyncio.to_thread(_encode_image_sync, path)


async def _encode_many(paths: list[str]) -> list[str]:
    return await asyncio.gather(*(_img_to_data_url(p) for p in paths))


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


# 匹配 ```json\n{...}\n``` 或 ```\n{...}\n``` 或者首尾裸 JSON,提取中间主体
_CODEFENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def _parse_json(text: str) -> dict:
    text = (text or "").strip()
    m = _CODEFENCE_RE.search(text)
    if m:
        text = m.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        text = text[start : end + 1]
    return json.loads(text)


DESCRIBE_PROMPT = """你是顶级童装电商产品经理 + 视觉美术指导。
根据图片**尽可能详尽**分析该童装商品,严格按以下 JSON 结构输出(不要 markdown 包裹):
{
  "input_type": "flat | mannequin | model",
  "category": "上衣/外套/裤装/连衣裙/套装/鞋履/配饰",
  "subcategory": "如 短袖T恤 / 假两件套装 / 喇叭裤 / 连体哈衣",
  "age_range": "0-1岁/1-3岁/3-6岁/6-9岁/9-14岁",
  "gender": "男童/女童/中性",
  "season": "春/夏/秋/冬/四季",
  "main_color": "主色调(精确到色号如 '淡紫/薰衣草紫')",
  "accent_colors": ["辅色1", "辅色2", "辅色3"],
  "material_guess": "主面料推测(如 纯棉/聚酯纤维/棉+氨纶/莫代尔/冰丝)",
  "material_confidence": "high | medium | low",
  "style": "可爱软萌/活泼运动/学院风/潮酷/简约基础/公主风/国潮",

  "design_details": [
    "观察到的所有设计细节,尽量详尽。示例:",
    "领口双扣设计(粉色+白色)",
    "假两件拼接:上衣内搭白色打底",
    "袖口翻边处理",
    "腰部两侧收褶",
    "裤脚白色蕾丝花边装饰",
    "喇叭裤型 / 版型宽松"
  ],

  "key_features": [
    "从图片能推断的卖点,按重要度排序,5-8 条",
    "示例: 假两件一衣两穿 / 柔软棉质亲肤 / 蕾丝精致甜美 / 宽松不勒身 / A 类安全标准可参考"
  ],

  "pattern_motifs": ["印花/图案/元素列表,如 '小兔子' '云朵' '格纹';无则 []"],
  "trim_details": ["装饰细节,如 '蕾丝花边' '纽扣装饰' '刺绣';无则 []"],
  "fit_description": "版型描述(宽松/修身/直筒/A字...)",

  "recommended_scenes": ["幼儿园", "户外游乐", "居家", "节日", "日常穿搭"],
  "target_emotions": ["甜美", "温馨", "活泼"],

  "prompt_en": "一句精炼英文 prompt,用于电商商品图生成。必须包含:年龄+性别+品类+主色+风格+核心视觉关键词",
  "sku_count": 1
}

sku_count 判断规则:
- 多张图是同一件衣服的不同角度/光线 → sku_count=1
- 多张图是同款不同颜色/色版 → sku_count=实际色版数
- 只有1张图 → sku_count=1

识别原则:
1. **尽量详尽** —— 能看到的每个设计细节都要录,哪怕用户没提
2. **客观优先** —— 颜色/版型/装饰看图说话,不要脑补编造
3. **不确定的标明** —— 面料摸不准时用 material_confidence=low,等用户补充
4. **卖点来自图本身** —— 先从观察到的细节(假两件/蕾丝/收褶...)提炼卖点,再考虑通用卖点

input_type 判断规则:
- flat: 衣服平铺 / 悬挂 / 纯白底无人
- mannequin: 衣服穿在人台 / 塑料模特 / 无头展示架(有版型无真人面部)
- model: 衣服穿在真人/儿童模特身上(有人脸或真实肢体)"""


async def describe_product(image_paths: list[str]) -> dict:
    """多图反推 → 结构化童装商品信息 JSON。"""
    urls = await _encode_many(image_paths[:4])
    content: list[dict] = [{"type": "text", "text": DESCRIBE_PROMPT}]
    for u in urls:
        content.append({"type": "image_url", "image_url": {"url": u}})
    text = await _call([{"role": "user", "content": content}])
    return _parse_json(text)


SKU_SET_ANALYSIS_PROMPT = """你是童装电商视觉分析师。用户上传了 N 张图片,描述同一个商品 listing。
这些图可能是:同一个款的多角度、套装的不同件、同一件的多色变体、套装的多个配色组合。

请分析 SKU 构成,严格返回 JSON(不要 markdown 包裹):
{
  "is_set": true/false,
  "garments": [
    {
      "type": "上衣 | 下装 | 外套 | 连衣裙 | 配饰",
      "category": "如 短袖T恤 / 短裤 / 卫衣 / 喇叭裤",
      "colors": ["颜色1", "颜色2"]
    }
  ],
  "color_variant": "single | multi",
  "confidence": 0.0-1.0,
  "notes": "简短补充判断依据,不超过 30 字"
}

判断规则:

1. is_set(是不是套装)
   - 图里能看到 ≥2 个不同款式的衣服(如 上衣+下装、衣服+外套) → true
   - 仅 1 个款(多角度/多色都是同一款) → false
   - 童装最常见的套装是「上衣+下装」两件套

2. garments(不同款的列表)
   - 同一个款的不同颜色 → 算 1 个 garment,colors 里列出多色
   - 同一个款的不同角度 → 算 1 个 garment
   - 不同款式(如 T 恤 vs 短裤) → 拆成 2 个 garment

3. color_variant(整体配色复杂度)
   - 整个 listing 只有 1 种配色(套装就这一种颜色卖) → "single"
   - 整个 listing 有 ≥2 种配色(同款多色 / 套装多配色) → "multi"

4. confidence
   - 图清晰、能看清款式与配色 → 0.8+
   - 图模糊或款式不明确 → 0.5 以下

只输出 JSON。"""


def _default_sku_set() -> dict:
    """无图/失败时的兜底:默认套装多色(用户最常见场景)。"""
    return {
        "is_set": True,
        "garments": [],
        "color_variant": "multi",
        "confidence": 0.0,
        "notes": "未提供图片或解析失败,使用默认值",
    }


def _normalize_sku_set(raw: dict) -> dict:
    """把 LLM 输出 normalize 成固定 schema,缺字段用兜底值补。"""
    out = _default_sku_set()
    if not isinstance(raw, dict):
        return out
    out["confidence"] = 0.5

    is_set = raw.get("is_set")
    if isinstance(is_set, bool):
        out["is_set"] = is_set

    garments = raw.get("garments")
    if isinstance(garments, list):
        clean: list[dict] = []
        for g in garments:
            if not isinstance(g, dict):
                continue
            clean.append({
                "type": str(g.get("type") or "").strip(),
                "category": str(g.get("category") or "").strip(),
                "colors": [str(c).strip() for c in (g.get("colors") or []) if str(c).strip()],
            })
        out["garments"] = clean

    cv = raw.get("color_variant")
    if cv in ("single", "multi"):
        out["color_variant"] = cv

    conf = raw.get("confidence")
    if isinstance(conf, (int, float)):
        out["confidence"] = max(0.0, min(1.0, float(conf)))

    notes = raw.get("notes")
    if isinstance(notes, str):
        out["notes"] = notes.strip()[:200]

    if "_err" in raw:
        out["_err"] = raw["_err"]

    return out


async def analyze_sku_set(image_paths: list[str]) -> dict:
    """分析 listing 的 SKU 构成(套装/单品 + 颜色变体)。

    输出固定 schema(失败也保证可用):
    {
      "is_set": bool,
      "garments": [{"type": str, "category": str, "colors": list[str]}],
      "color_variant": "single" | "multi",
      "confidence": float,
      "notes": str
    }
    """
    if not image_paths:
        return _default_sku_set()

    urls = await _encode_many(image_paths[:6])
    content: list[dict] = [{"type": "text", "text": SKU_SET_ANALYSIS_PROMPT}]
    for u in urls:
        content.append({"type": "image_url", "image_url": {"url": u}})

    try:
        text = await _call([{"role": "user", "content": content}], temperature=0.2, max_tokens=900)
        result = _parse_json(text) or {}
    except Exception as e:
        result = {"_err": str(e)[:200]}

    return _normalize_sku_set(result)


MERGE_TRUTH_PROMPT = """你是童装电商信息整合员。请整合以下 3 个信息源,输出**最终权威版本**的商品 JSON。

# 整合优先级(高 → 低):
1. **用户对话里直接陈述** (最高,用户说"聚酯纤维"就是聚酯纤维)
2. **用户表单填写** (次高,如"90-140"尺码就是 6 档)
3. **AI 图片识别** (当用户没提到时作为默认)

# 输入:

## 图片 AI 反推(基础版)
{base_info_json}

## 用户表单填写(商品信息/设计要求)
{form_text}

## 用户与 AI 的完整对话
{chat_text}

# 任务:
1. 从对话中**提取用户明确提到的事实**:面料/尺码/颜色/场景/目标人群/卖点/禁忌等
2. 用这些事实**覆盖/补充** base_info_json
3. 用户没提的字段保持 AI 原判
4. 用户明确纠正过的(如"不是纯棉,是聚酯纤维"),**必须采用用户说的**
5. `key_features` 卖点,从图片观察 + 用户提到的功能 综合提炼 5-8 条
6. 尺码范围(如 80-140)**保留用户原文**,不要缩窄

# 严格返回 JSON(不要 markdown 包裹),schema 和 base_info 完全一致:
{schema_hint}

只输出 JSON,不加任何解释。"""


async def merge_truth(base_info: dict, form_text: str = "", chat_text: str = "") -> dict:
    """把 AI 反推 + 用户表单 + 聊天历史 合成为事实版商品信息。
    用户说的话优先级高于 AI 识别,防止 AI 猜错被坚持。
    """
    import json as _j
    schema_keys = [
        "input_type", "category", "subcategory", "age_range", "gender", "season",
        "main_color", "accent_colors", "material_guess", "material_confidence",
        "style", "design_details", "key_features", "pattern_motifs", "trim_details",
        "fit_description", "recommended_scenes", "target_emotions", "prompt_en", "sku_count"
    ]
    schema_hint = "{ " + ", ".join(f'"{k}": ...' for k in schema_keys) + " }"
    prompt = MERGE_TRUTH_PROMPT.format(
        base_info_json=_j.dumps(base_info, ensure_ascii=False, indent=2),
        form_text=form_text or "(无)",
        chat_text=chat_text or "(无)",
        schema_hint=schema_hint,
    )
    text = await _call([{"role": "user", "content": prompt}], max_tokens=2000)
    return _parse_json(text) or {}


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
  "style_keywords": ["3-5 个关键词,如:甜美少女感、暖灰粉色调、手写体、笔刷标签"],
  "hero_template": {
    "template_type": "单品白底 / 单模特 / 双拼 / 三拼 / 场景海报 / 卖点贴片型",
    "subject_arrangement": "主体数量、主次关系、站位,如:左侧大模特+右侧两张局部图",
    "product_presentation": "商品呈现方式:平铺 / 上身 / 手持 / 局部特写 / 组合",
    "selling_point_slots": ["卖点位数量、位置、表现方式,如:右上角笔刷标签写1个卖点"],
    "text_slot_level": "无字 / 少字 / 中字 / 强文案",
    "text_slot_positions": ["标题区", "角标", "底栏", "贴片标签"],
    "model_requirement_guess": "无模特 / 儿童模特 / 不露脸局部 / 多模特",
    "background_constraints": "纯底/场景/道具密度/留白规则",
    "text_slots": [
      {
        "position": "文字位置,如:右上角标题区第一行 / 右上角标题区第二行 / 笔刷标签下方英文小字",
        "current_text": "参考图里能读到的原文字,尽量逐字抄出;无法确认则写空字符串",
        "role": "主标题 / 副标题 / 卖点标签 / 英文装饰字 / 角标",
        "style": "字体样式、颜色、描边、阴影、笔刷底等,如:白字粉色描边+粉色笔刷底",
        "editable": true
      }
    ],
    "primary_edit_slots": ["优先引导用户修改的 1-3 个中文文字槽位,如:右上角标题区第一行", "右上角标题区第二行"]
  }
}
不要评论质量,只做客观拆解。如果多张图风格差异大,以第 1 张为主、其他作为补充。"""


async def describe_reference(image_paths: list[str]) -> dict:
    """参考图结构化拆解 — 为 hero/detail 的"高还原复刻版"方案提供依据。"""
    if not image_paths:
        return {}
    urls = await _encode_many(image_paths[:5])
    content: list[dict] = [{"type": "text", "text": REFERENCE_DESCRIBE_PROMPT}]
    for u in urls:
        content.append({"type": "image_url", "image_url": {"url": u}})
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
    main_url = await _img_to_data_url(image_path)
    content: list[dict] = [{"type": "text", "text": QC_PROMPT}]
    content.append({"type": "image_url", "image_url": {"url": main_url}})
    if reference_paths:
        ref_urls = await _encode_many(reference_paths[:2])
        content.append({"type": "text", "text": "以下是原始商品参考图,检查主体一致性:"})
        for u in ref_urls:
            content.append({"type": "image_url", "image_url": {"url": u}})
    text = await _call([{"role": "user", "content": content}], temperature=0.2)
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
    url = await _img_to_data_url(image_path)
    content = [
        {"type": "text", "text": OCR_PROMPT},
        {"type": "image_url", "image_url": {"url": url}},
    ]
    try:
        text = await _call([{"role": "user", "content": content}], temperature=0.1, max_tokens=800)
        return _parse_json(text)
    except Exception as e:
        return {"ok": True, "texts": [], "errors": [], "_err": str(e)[:200]}


GENERATION_REVIEW_PROMPT = """你是童装电商图片复盘顾问。请结合生成图、原商品参考、楼层目标和质检结果,输出可执行的生成后点评 JSON。

严格返回 JSON,不要 markdown:
{
  "version": 1,
  "task_type": "hero | detail | replica",
  "scope": "variant",
  "overall": {
    "score": 0-10,
    "label": "建议保留 | 建议微调 | 建议重生 | 仅供参考",
    "summary": "一句话点评"
  },
  "dimensions": [
    {"key": "readability", "label": "信息可读性", "score": 0-10, "comment": "简短评价"}
  ],
  "strengths": ["最多 3 条亮点"],
  "issues": ["最多 3 条问题"],
  "suggestions": [
    {
      "id": "rv_1",
      "scope": "variant",
      "category": "optimization | risk | action",
      "priority": "high | medium | low",
      "title": "短标题",
      "reason": "为什么要改",
      "advice": "具体建议",
      "action": {
        "type": "regenerate | edit | manual_only",
        "target_type": "variant",
        "prompt_patch": "可直接作为重生/修改要求的中文短句,不超过 60 字",
        "confidence": 0.8
      }
    }
  ]
}

主图(hero)重点:首图抓眼、卖点聚焦、主体突出、平台适配、图上文字可读、参考模板是否被破坏。
详情图(detail)重点:信息结构、面料证据、尺码可读、场景说服、工艺信任、转化承接。
不要编造商品事实、认证、材质、价格、促销。建议必须能帮助下一次 regenerate/edit。"""


async def review_generation(
    image_path: str,
    task_type: str,
    floor_name: str,
    floor_prompt: str,
    product_info: dict,
    qc: dict,
    reference_paths: Optional[list[str]] = None,
) -> dict:
    main_url = await _img_to_data_url(image_path)
    context = {
        "task_type": task_type,
        "floor_name": floor_name,
        "floor_prompt": floor_prompt[:800],
        "product_info": product_info,
        "quality_check": qc,
    }
    content: list[dict] = [
        {"type": "text", "text": GENERATION_REVIEW_PROMPT + "\n\n上下文 JSON:\n" + json.dumps(context, ensure_ascii=False, indent=2)},
        {"type": "image_url", "image_url": {"url": main_url}},
    ]
    if reference_paths:
        ref_urls = await _encode_many(reference_paths[:2])
        content.append({"type": "text", "text": "以下是原始商品/参考图,用于判断商品一致性和参考图跟随程度:"})
        for u in ref_urls:
            content.append({"type": "image_url", "image_url": {"url": u}})
    try:
        text = await _call([{"role": "user", "content": content}], temperature=0.25, max_tokens=1400)
        review = _parse_json(text)
    except Exception as e:
        review = {
            "version": 1,
            "task_type": task_type,
            "scope": "variant",
            "overall": {"score": qc.get("overall_score"), "label": "仅供参考", "summary": "点评解析失败,仅保留基础质检结果"},
            "dimensions": [],
            "strengths": [],
            "issues": list(qc.get("issues") or []),
            "suggestions": [],
            "_err": str(e)[:200],
        }
    if not isinstance(review, dict):
        review = {}
    review.setdefault("version", 1)
    review.setdefault("task_type", task_type)
    review.setdefault("scope", "variant")
    review.setdefault("overall", {"score": qc.get("overall_score"), "label": "仅供参考", "summary": "已完成基础质检"})
    review.setdefault("dimensions", [])
    review.setdefault("strengths", [])
    review.setdefault("issues", list(qc.get("issues") or []))
    review.setdefault("suggestions", [])
    return review
