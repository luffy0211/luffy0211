"""Agent 对话编排:状态机 + Qwen 流式 (叮当风格)。"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import AsyncIterator, Optional

logger = logging.getLogger("agent")

from sqlmodel import select

from services_v2 import qwen_chat
from services_v2.db import Floor, Message, Task, Variant, get_session
from services_v2.system_prompts import (
    AGENT_SYSTEM_PROMPT,
    PLAN_3_STYLES_PROMPT,
    PLAN_HERO_STYLES_PROMPT,
    PLAN_REFERENCE_PROMPT,
    PLAN_HERO_TEMPLATE_PROMPT,
    FLOOR_PLAN_PROMPT,
    GENERATION_SUMMARY_PROMPT,
    READINESS_CHECK_PROMPT,
    build_dynamic_suggestion_prompt,
)


_TEXT_LINE_PATTERNS = [
    re.compile(r"第\s*[一二两123１２３]\s*行\s*[:：]\s*(.+)"),
    re.compile(r"^[1１]\s*[.、:：]\s*(.+)"),
    re.compile(r"第\s*[二两2２]\s*行\s*[:：]\s*(.+)"),
    re.compile(r"^[2２]\s*[.、:：]\s*(.+)"),
]


def _extract_template_copy(user_text: str) -> list[str]:
    lines: list[str] = []
    if not user_text:
        return lines
    for raw in user_text.splitlines():
        line = raw.strip()
        if not line:
            continue
        for idx, pattern in enumerate(_TEXT_LINE_PATTERNS):
            m = pattern.search(line)
            if not m:
                continue
            text = m.group(1).strip().strip("，,。；; ")
            if text:
                slot_index = 0 if idx < 2 else 1
                while len(lines) <= slot_index:
                    lines.append("")
                lines[slot_index] = text
            break
    return [line for line in lines if line]


def _persist_template_copy(task_id: int, user_text: str) -> bool:
    copy_lines = _extract_template_copy(user_text)
    if not copy_lines:
        return False
    with get_session() as s:
        task = s.get(Task, task_id)
        if not task:
            return False
        settings = json.loads(task.settings or "{}")
        settings["hero_selling_points"] = copy_lines
        settings.setdefault("hero_text_level", "少量短句")
        task.settings = json.dumps(settings, ensure_ascii=False)
        s.add(task)
        s.commit()
    return True


def _is_direct_copy_update(task: Task, user_message: str) -> bool:
    if not task:
        return False
    try:
        settings = json.loads(task.settings or "{}")
    except Exception:
        settings = {}
    if task.type != "hero" or settings.get("hero_mode") != "template_reference":
        return False
    return bool(_extract_template_copy(user_message))


def _template_copy_ack(task_id: int, user_message: str) -> str:
    copy_lines = _extract_template_copy(user_message)
    preview = " / ".join(copy_lines[:2]) if copy_lines else "已记录图上文案"
    return f"已收到图上文案，我会直接按参考图排版出图：{preview}。接下来请选择 A / B 方案，或直接回复「生成」开始主图生成。"


def _is_template_generate_intent(task: Task, user_message: str) -> bool:
    if not task:
        return False
    try:
        settings = json.loads(task.settings or "{}")
    except Exception:
        settings = {}
    if task.type != "hero" or settings.get("hero_mode") != "template_reference":
        return False
    normalized = (user_message or "").strip()
    return normalized in {"继续", "生成", "开始生成", "直接生成", "出图", "生成图片", "生成主图", "ok", "OK", "好", "可以", "没问题"}


def _template_plan_ack() -> str:
    return "好的，我来按参考图继续处理，请稍候…"


def _is_template_copy_suggestion_intent(task: Task, user_message: str) -> bool:
    if not task:
        return False
    try:
        settings = json.loads(task.settings or "{}")
    except Exception:
        settings = {}
    if task.type != "hero" or settings.get("hero_mode") != "template_reference":
        return False
    normalized = (user_message or "").strip()
    triggers = {
        "先给我推荐文案",
        "推荐文案",
        "给我推荐文案",
        "帮我想文案",
        "你先帮我出文案",
        "先出文案建议",
        "先给建议",
        "文案建议",
    }
    return normalized in triggers


async def _generate_template_copy_suggestions(task_id: int) -> str:
    task = _get_task(task_id)
    if not task:
        return "任务不存在。"
    settings = json.loads(task.settings or "{}")
    ref_analysis = settings.get("reference_analysis") or {}
    hero_template = ref_analysis.get("hero_template") if isinstance(ref_analysis, dict) else {}
    info = json.loads(task.product_info or "{}")
    current_points = settings.get("hero_selling_points") or info.get("key_features") or []
    current_points_text = "、".join(map(str, current_points)) if isinstance(current_points, list) else str(current_points or "")
    slot_positions = "、".join(map(str, hero_template.get("text_slot_positions") or [])) or "按参考图文字位置"
    text_level = hero_template.get("text_slot_level") or settings.get("hero_text_level") or "少量短句"
    prompt = f"""你是童装电商主图文案策划。请基于当前商品信息和参考图文字结构，输出 3 组适合直接放到图片上的中文短文案建议。

要求：
- 只输出给用户看的简洁 Markdown，不要 JSON
- 每组最多两行，对应图片里的两处主文字
- 文案必须短，可直接上图，不能像详情页长句
- 不编造成分、认证、价格、功能承诺
- 要贴合商品事实、参考图文字密度和童装电商语气
- 如果参考图适合弱文字，就保持克制

商品信息：{json.dumps(info, ensure_ascii=False)}
当前可用卖点：{current_points_text or '待AI提炼'}
参考图文字位置：{slot_positions}
参考图文字密度：{text_level}
用户任务：主图模板参考，版式锁定，只需要给图上文字建议

输出格式示例：
## 可直接上图的文案建议
- 方案 1：第一行：xxx / 第二行：xxx
- 方案 2：第一行：xxx / 第二行：xxx
- 方案 3：第一行：xxx / 第二行：xxx

最后再补一句：可以直接选一组，也可以让我继续改短一点/更像参考图一点。"""
    text = await qwen_chat.chat([
        {"role": "user", "content": prompt}
    ], temperature=0.6, max_tokens=600)
    return _clean_markdown(text)


def _template_generation_ready(task_id: int) -> bool:
    task = _get_task(task_id)
    if not task:
        return False
    try:
        settings = json.loads(task.settings or "{}")
    except Exception:
        return False
    points = settings.get("hero_selling_points")
    if isinstance(points, list):
        return bool([p for p in points if str(p).strip()])
    return bool(str(points or "").strip())


def _auto_confirm_template_plan(task_id: int) -> bool:
    task = _get_task(task_id)
    if not task:
        return False
    try:
        settings = json.loads(task.settings or "{}")
    except Exception:
        settings = {}
    ref_analysis = settings.get("reference_analysis") or {}
    hero_template = ref_analysis.get("hero_template") if isinstance(ref_analysis, dict) else None
    if task.type != "hero" or settings.get("hero_mode") != "template_reference" or not hero_template:
        return False
    with get_session() as s:
        t = s.get(Task, task_id)
        if not t:
            return False
        t.plan_selected = "A"
        t.status = "confirmed"
        s.add(t)
        s.commit()
    return True


def _save_template_generation_message(task_id: int) -> None:
    _save_message(task_id, "assistant", "已确认按当前图上文案直接生成，布局继续严格按参考图执行，正在开始主图生成…")


def _load_history(task_id: int, limit: int = 20) -> list[dict]:
    with get_session() as s:
        msgs = s.exec(
            select(Message).where(Message.task_id == task_id).order_by(Message.id.desc()).limit(limit)
        ).all()
    msgs = list(reversed(msgs))
    return [{"role": m.role, "content": m.content} for m in msgs if m.role in ("user", "assistant")]


def _clean_markdown(text: str) -> str:
    """去掉 LLM 有时会把整段回复包在 ``` ... ``` 里的坏习惯。"""
    t = text.strip()
    if t.startswith("```"):
        # 去掉首行 ``` 或 ```xxx
        first_nl = t.find("\n")
        if first_nl >= 0:
            t = t[first_nl + 1:]
        else:
            t = t[3:]
        # 去掉末尾 ```
        if t.rstrip().endswith("```"):
            t = t.rstrip()[:-3].rstrip()
    return t


def _save_message(task_id: int, role: str, content: str, meta: Optional[dict] = None) -> None:
    if role == "assistant":
        content = _clean_markdown(content)
    with get_session() as s:
        m = Message(task_id=task_id, role=role, content=content, meta=json.dumps(meta, ensure_ascii=False) if meta else None)
        s.add(m); s.commit()


def _get_task(task_id: int) -> Optional[Task]:
    with get_session() as s:
        return s.get(Task, task_id)


def _safe_load_json(value: str | None, default=None):
    if not value:
        return default
    try:
        return json.loads(value)
    except Exception:
        return default


def _suggestion_context(task: Task, settings: dict, history: list[dict], plans_obj: Optional[dict] = None, floors: Optional[list[Floor]] = None, variants: Optional[list[Variant]] = None, extra: Optional[dict] = None) -> dict:
    context = {
        "task": {
            "id": task.id,
            "type": task.type,
            "title": task.title,
            "status": task.status,
            "platform": settings.get("platform", "淘宝"),
            "selected_plan": task.plan_selected,
        },
        "product_info": _safe_load_json(task.product_info, {}) or {},
        "settings": {
            k: v for k, v in settings.items()
            if k in (
                "platform", "floors_count", "language", "extra", "product_info", "reference_analysis",
                "hero_mode", "hero_flatlay_mode", "hero_selling_points", "hero_first_image_style", "hero_model_requirement",
                "hero_text_level", "hero_visual_taboo", "hero_template_summary",
            )
            and not (k == "reference_analysis" and settings.get("hero_flatlay_mode") == "only")
        },
        "recent_history": history[-8:],
    }
    if plans_obj:
        context["plans"] = plans_obj
    if floors is not None:
        context["floors"] = [
            {"id": f.id, "order": f.order, "name": f.name, "prompt": (f.prompt or "")[:300], "aspect_ratio": f.aspect_ratio, "preserve": getattr(f, "preserve", None)}
            for f in floors
        ]
    if variants is not None:
        context["variants"] = [
            {"id": v.id, "floor_id": v.floor_id, "is_current": v.is_current, "quality_score": v.quality_score, "quality": _safe_load_json(v.quality_json, {}) or {}}
            for v in variants
        ]
    if extra:
        context.update(extra)
    return context


async def _generate_dynamic_suggestions(task: Task, stage: str, context: dict) -> Optional[dict]:
    prompt = build_dynamic_suggestion_prompt(task.type, stage, context)
    try:
        result = await qwen_chat.chat_json(
            [{"role": "user", "content": prompt}],
            temperature=0.35,
            max_tokens=1600,
        )
    except Exception as e:
        print(f"[dynamic_suggestions] {stage} failed: {e}")
        return None
    if not isinstance(result, dict) or not isinstance(result.get("suggestions"), list):
        return None
    result["version"] = 1
    result["task_type"] = result.get("task_type") or task.type
    result["stage"] = result.get("stage") or stage
    result["suggestions"] = result.get("suggestions", [])[:4]
    return result


def _attach_suggestions(plans_obj: dict, suggestions: Optional[dict]) -> dict:
    if suggestions:
        plans_obj["dynamic_suggestions"] = suggestions
    return plans_obj


def _build_system_prompt(task: Task) -> str:
    info = task.product_info or "{}"
    prompt = _localize(AGENT_SYSTEM_PROMPT.format(product_info=info, status=task.status), task.type)
    settings = json.loads(task.settings or "{}")
    ref_analysis = settings.get("reference_analysis") or {}
    if task.type == "hero" and settings.get("hero_mode") == "template_reference" and isinstance(ref_analysis, dict) and ref_analysis.get("hero_template"):
        prompt += """

# 当前任务是「参考模板驱动主图」
- 参考图模板是主控信息,不要引导用户修改版式、布局、主体摆放、背景结构。
- 布局默认完全依赖参考图,用户只需要确认/修改图片上的文字内容和文字样式。
- 当用户已经给出要替换的图片文字时,直接继续正常对话,不要只回复"请稍候"。
- 只有当用户明确只说"继续"/"可以"/"ok"/"好"时,才回复一句:"好的,我来按参考模板生成 2 套文字方案,请稍候…"
- 不要说"3 套创意方案",不要说"楼层",统一说"主图文字方案"和"按参考图生成"。
"""
    return prompt


KICKOFF_PROMPT = """基于以下商品反推信息,请按你的回复模板格式,输出**第一条对话**:

## 商品反推(JSON)
{product_info}

## 用户表单填写
- 任务类型: {task_type}
- 商品名称: {product_name}
- 商品信息: {product_basic_info}
- 楼层数量: {layer}
- 图片分辨率: {image_size}
- 目标平台: {platform}
- 设计要求: {design_req}

请严格按以下结构输出 Markdown(**直接输出 Markdown 文本,禁止用 ``` 反引号包裹任何部分!**):

---模板开始---

通过观察产品图片,我识别到这是一款**[X 风格 + 品类]**,包含:
- [设计细节要点 1,具体到颜色/版型/配件]
- [设计细节要点 2]
- [设计细节要点 3,可选]

为了设计更精准的{task_goal}策略,我需要补充以下产品信息:

### 📋 需补充信息清单

{checklist_table}

请回复"继续"或提供上述参数,我将进入下一阶段为您生成创意方案。

---模板结束---

要求:
- 第一段"识别结果"必须结合反推里的具体信息(品类/配色/版型/装饰细节)
- 信息清单中"需要了解的内容"部分,如果用户已在商品信息里提到,简化为"(已提供:XXX)"
- **禁止**用 ```markdown 或 ``` 把整个回复包起来!直接输出 Markdown 原文
- 不要输出 "---模板开始---" / "---模板结束---" 这两行,只输出模板里的内容"""


# Different checklists for different task types.
# Hero (主图): focus on platform rules + 1-2 core selling points + visual style;
# don't ask about craftsmanship or long scene lists.
_CHECKLIST_HERO = """| 信息类别 | 需要了解的内容 |
|---------|--------------|
| **核心卖点** | 1-2 个必须出现在主图里的强卖点(如:A 类、不起球、凉感) |
| **目标人群** | 具体年龄段(如:3-6 岁女童) |
| **平台风格偏好** | 淘宝偏信任感 / 抖店偏冲击力 / 小红书偏氛围感 |
| **视觉禁区** | 不想出现的元素(如:不要真人脸、不要竞品色) |"""

_CHECKLIST_DETAIL = """| 信息类别 | 需要了解的内容 |
|---------|--------------|
| **面料材质** | 具体成分(如:纯棉、莫代尔、冰丝等)及含量百分比 |
| **尺码规格** | 适用年龄范围、身高体重建议、具体尺码表 |
| **核心卖点** | 主打功能(如:透气吸汗、柔软亲肤、不起球等) |
| **使用场景** | 适合季节(夏季/四季)、穿着场合(睡觉/居家玩耍等) |
| **工艺细节** | 特殊工艺(如无骨缝制、环保印染等) |
| **目标人群** | 具体年龄段(如:3-8 岁女童) |"""

_CHECKLIST_REPLICA = """| 信息类别 | 需要了解的内容 |
|---------|--------------|
| **复刻目标** | 想复刻的爆款链接/截图要点 |
| **可变元素** | 换模特 / 换背景 / 换配色 哪些可以改 |
| **不可变元素** | 必须 100% 保留的细节(版型/花纹/配件) |
| **目标人群** | 具体年龄段 |"""

_CHECKLIST_MAP = {
    "hero": _CHECKLIST_HERO,
    "detail": _CHECKLIST_DETAIL,
    "replica": _CHECKLIST_REPLICA,
}

_TASK_GOAL_MAP = {
    "hero": "主图视觉",
    "detail": "详情页",
    "replica": "复刻",
}


def _localize(text: str, task_type: str) -> str:
    """Adapt detail-page-centric prompt templates to hero/replica tasks
    by swapping '详情页' → '主图' / '复刻' and '楼层' → '主图张' / '复刻帧'.
    No-op for detail tasks."""
    if task_type == "detail" or not task_type:
        return text
    if task_type == "hero":
        return (
            text.replace("详情页", "主图")
                .replace("楼层规划说明", "主图规划说明")
                .replace("楼层", "主图")
        )
    if task_type == "replica":
        return text.replace("详情页", "复刻").replace("楼层", "复刻帧")
    return text


_EXTRA_CHECKS = {
    "hero": "# 主图额外检查:\n- 平台风格偏好已明确(淘宝/抖店/小红书/TikTok)\n- 主图数量已定",
    "detail": "# 详情页额外检查:\n- 楼层数量已定\n- 平台已定(影响文案语气)",
    "replica": "# 复刻额外检查:\n- 参考图已上传\n- 可变元素/不可变元素已明确",
}


async def check_readiness(task_id: int) -> dict:
    """判断当前信息够不够生成方案。返回 {ready, completeness, confirmed, missing, suggestion}。"""
    task = _get_task(task_id)
    if not task:
        return {"ready": False, "missing": [{"field": "task", "question": "任务不存在"}]}
    settings = json.loads(task.settings or "{}")
    # 平铺模式：无需面料/尺码/人群，直接就绪
    if task.type == "hero" and settings.get("hero_flatlay_mode") == "only":
        return {
            "ready": True,
            "completeness": 95,
            "confirmed": {"模式": "平铺/挂拍，全部无人物"},
            "missing": [],
            "suggestion": "直接生成平铺图，无需补充更多信息",
        }
    history = _load_history(task_id, limit=40)
    user_text = "\n".join(m["content"] for m in history if m["role"] == "user")
    if task.type == "hero" and settings.get("hero_mode") == "template_reference":
        ref_analysis = settings.get("reference_analysis") or {}
        hero_template = ref_analysis.get("hero_template") if isinstance(ref_analysis, dict) else None
        if isinstance(hero_template, dict) and hero_template:
            text_slots = hero_template.get("text_slots") or []
            primary_slots = hero_template.get("primary_edit_slots") or []
            has_user_copy = False
            normalized_user_text = user_text.strip()
            if len(normalized_user_text) >= 4:
                copy_tokens = ("第一行", "第二行", "标题", "文案", "改成", "换成", "文字")
                line_patterns = [r"第[一二两123１２３]\s*行\s*[:：]", r"[1１2２]\s*[.、:：]"]
                has_user_copy = any(token in normalized_user_text for token in copy_tokens) or any(re.search(pattern, normalized_user_text, re.I) for pattern in line_patterns)
                if not has_user_copy:
                    quoted_cn = re.findall(r"[『「“\"]([^『」”\"]{2,24})[』」”\"]", normalized_user_text)
                    if len(quoted_cn) >= 2:
                        has_user_copy = True
                if not has_user_copy:
                    cn_lines = [line.strip() for line in normalized_user_text.splitlines() if line.strip() and any("一" <= ch <= "鿿" for ch in line)]
                    short_cn_lines = [line for line in cn_lines if len(line) <= 24]
                    if len(short_cn_lines) >= 2:
                        has_user_copy = True
            user_wants_auto = normalized_user_text in {"继续", "生成方案", "ok", "OK", "好", "可以", "没问题"}
            if not has_user_copy and not user_wants_auto:
                return {
                    "ready": False,
                    "completeness": 75,
                    "confirmed": {
                        "参考模板": "已锁定,布局按参考图",
                        "需修改文字": "、".join(map(str, primary_slots or [s.get("position") for s in text_slots[:2] if isinstance(s, dict)])) or "右上角两行中文",
                    },
                    "missing": [{
                        "field": "image_copy",
                        "question": "请确认图片右上角两行中文要改成什么?例如:第一行:清凉一夏 第二行:舒适出街百搭",
                        "why": "主图布局会按参考图生成,真正需要用户决策的是图上中文文案",
                        "ai_guess": "可用商品卖点自动生成,但建议用户确认",
                    }],
                    "suggestion": "只需要回复图片上的中文文案,不用改排版布局",
                }
            return {
                "ready": True,
                "completeness": 95,
                "confirmed": {
                    "参考模板": "已锁定,布局按参考图",
                    "文字位置": "、".join(map(str, hero_template.get("text_slot_positions") or [])) or "按参考图",
                    "文字密度": hero_template.get("text_slot_level") or "按参考图",
                    "平台": settings.get("platform", "淘宝"),
                },
                "missing": [],
                "suggestion": "布局会按参考图执行,如需调整只改图片文字和文字样式即可",
            }
    type_map = {"detail": "详情页", "hero": "主图", "replica": "复刻"}
    form_text = json.dumps({
        "商品名称": task.title,
        "商品信息": settings.get("product_info", ""),
        "设计要求": settings.get("extra", ""),
        "楼层数": settings.get("floors_count"),
        "平台": settings.get("platform"),
        "主图卖点": settings.get("hero_selling_points", ""),
        "首图策略": settings.get("hero_first_image_style", ""),
        "模特策略": settings.get("hero_model_requirement", ""),
        "文字强度": settings.get("hero_text_level", ""),
        "视觉禁区": settings.get("hero_visual_taboo", ""),
    }, ensure_ascii=False, indent=2)
    history = _load_history(task_id, limit=40)
    chat_text = "\n".join(f"{m['role']}: {m['content']}" for m in history) or "(暂无对话)"

    prompt = READINESS_CHECK_PROMPT.format(
        product_info=task.product_info or "{}",
        form_text=form_text,
        chat_text=chat_text,
        task_type_cn=type_map.get(task.type, task.type),
        task_goal=_TASK_GOAL_MAP.get(task.type, "内容"),
        extra_checks=_EXTRA_CHECKS.get(task.type, ""),
    )
    try:
        result = await qwen_chat.chat_json(
            [{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=1500,
        )
    except Exception as e:
        print(f"[check_readiness] failed, fallback to ready=true: {e}")
        return {"ready": True, "completeness": 70, "confirmed": {}, "missing": [], "suggestion": "", "_fallback": str(e)[:200]}
    if not isinstance(result, dict):
        return {"ready": True, "completeness": 70, "confirmed": {}, "missing": [], "_raw": str(result)[:200]}

    # === 后置守卫:防止模型在用户明确说过面料后还列 missing ===
    # 用户说过这些关键词 → 面料一定算满足,即便模型没带百分比
    import re as _re
    material_patterns = _re.compile(
        r"(纯棉|全棉|100\s*%?\s*棉|100%纯棉|聚酯纤维|涤纶|莫代尔|冰丝|棉\s*\+\s*氨纶|莱卡|亚麻|羊毛|珊瑚绒|法兰绒|羽绒|尼龙|灯芯绒)"
    )
    chat_has_material = bool(material_patterns.search(chat_text))
    form_has_material = bool(material_patterns.search(form_text))
    if chat_has_material or form_has_material:
        # 覆盖模型误判:从 missing 里剔除 material
        result["missing"] = [m for m in (result.get("missing") or []) if m.get("field") != "material"]
        # confirmed 里补一条
        conf = result.get("confirmed") or {}
        if not conf.get("material"):
            match = material_patterns.search(chat_text) or material_patterns.search(form_text)
            conf["material"] = f"{match.group(1) if match else '已提供'}(来自用户{'对话' if chat_has_material else '表单'})"
            result["confirmed"] = conf

    # visual_taboo / 卖点数量不达标都不应阻塞 ready
    result["missing"] = [
        m for m in (result.get("missing") or [])
        if m.get("field") not in ("visual_taboo", "selling_points", "scene", "platform_style")
    ]

    # 若 missing 已清空,强制 ready=true
    if not result.get("missing"):
        result["ready"] = True
        if result.get("completeness", 0) < 80:
            result["completeness"] = 85

    return result


def _save_readiness_message(task_id: int, readiness: dict) -> None:
    missing = readiness.get("missing") or []
    confirmed = readiness.get("confirmed") or {}
    completeness = readiness.get("completeness", 0)
    suggestion = readiness.get("suggestion") or ""
    task = _get_task(task_id)
    settings = json.loads(task.settings or "{}") if task else {}
    ref_analysis = settings.get("reference_analysis") or {}
    is_template_hero = bool(task and task.type == "hero" and settings.get("hero_mode") == "template_reference" and isinstance(ref_analysis, dict) and ref_analysis.get("hero_template"))

    if is_template_hero:
        lines = [f"主图文字信息完整度 **{completeness}/100**:", ""]
        if confirmed:
            lines.append("### 已确认")
            for k, v in confirmed.items():
                if isinstance(v, list):
                    v = "、".join(map(str, v))
                lines.append(f"- **{k}**:{v}")
            lines.append("")
        if missing:
            lines.append("### 还需要确认")
            for m in missing:
                lines.append(f"- **{m.get('field', '?')}**:{m.get('question', '?')}")
            lines.append("")
            lines.append("### AI 可先帮您出图上文案建议")
            lines.append("- 如果您不想自己想字，可以直接回复:「先给我推荐文案」")
            lines.append("- 系统会基于商品图、参考图文字槽位和当前卖点，自动给您 3 组可直接上图的短文案")
            lines.append("")
        if suggestion:
            lines.append(f"> {suggestion}")
        lines.append("")
        lines.append("**布局会按参考图执行。确认图片文字和文字样式后，您可以直接回复文案，也可以先让我给您几组推荐文案。**")
        message = "\n".join(lines)
        history = _load_history(task_id, limit=6)
        last_assistant = next((m for m in reversed(history) if m.get("role") == "assistant"), None)
        if last_assistant and (last_assistant.get("content") or "").strip() == message.strip():
            return
        _save_message(task_id, "assistant", message, meta={"readiness": readiness})
        return

    lines = [f"在为您设计方案前,我先快速核对一下信息完整度(当前 **{completeness}/100**):", ""]
    if confirmed:
        lines.append("### ✅ 已确认")
        for k, v in confirmed.items():
            if isinstance(v, list):
                v = "、".join(map(str, v))
            lines.append(f"- **{k}**:{v}")
        lines.append("")
    if missing:
        lines.append("### ❓ 还需要您补充(AI 识别不到)")
        lines.append("")
        lines.append("| 字段 | 问题 | AI 猜测 | 为什么要问 |")
        lines.append("|------|------|---------|-----------|")
        for m in missing:
            field = m.get("field", "?")
            q = m.get("question", "?")
            guess = m.get("ai_guess", "—")
            why = m.get("why", "")
            lines.append(f"| {field} | {q} | {guess} | {why} |")
        lines.append("")
    if suggestion:
        lines.append(f"> {suggestion}")
    lines.append("")
    lines.append("**补完这些信息后,回复「继续」或「生成方案」,我就进入创意方案设计。**")
    _save_message(task_id, "assistant", "\n".join(lines), meta={"readiness": readiness})


async def kickoff_intro(task_id: int) -> str:
    """创建任务 + 反推完成后,让 Agent 主动发第一条识别 + 清单消息。"""
    task = _get_task(task_id)
    if not task:
        return ""
    logger.info("[agent:T%d] kickoff_intro: type=%s", task_id, task.type)
    info = task.product_info or "{}"
    settings = json.loads(task.settings or "{}")

    # 平铺模式：用户已在表单选定平铺/挂拍，直接自动确认，无需再选 A/B
    if task.type == "hero" and settings.get("hero_flatlay_mode") == "only":
        info_obj = json.loads(info or "{}")
        subcategory = info_obj.get("subcategory") or info_obj.get("category") or "商品"
        plan_id = settings.get("hero_flatlay_plan", "A").upper()
        mode_label = "全挂拍图" if plan_id == "B" else "全平铺图"
        text = f"商品图已看完，这是一款**{subcategory}**。已选择**{mode_label}**模式，无需模特，正在自动确认方案…"
        _save_message(task_id, "assistant", text)
        await generate_plans(task_id)
        return text

    ref_analysis = settings.get("reference_analysis") or {}
    hero_template = ref_analysis.get("hero_template") if isinstance(ref_analysis, dict) else None
    if task.type == "hero" and settings.get("hero_mode") == "template_reference" and hero_template:
        info_obj = json.loads(info or "{}")
        points = settings.get("hero_selling_points") or "、".join(map(str, (info_obj.get("key_features") or [])[:2])) or "待确认"
        text_slots = hero_template.get("text_slots") or []
        primary_slots = hero_template.get("primary_edit_slots") or []
        editable_slots = [s for s in text_slots if isinstance(s, dict) and s.get("editable", True)]
        cn_slots = [s for s in editable_slots if any("一" <= ch <= "鿿" for ch in str(s.get("current_text") or ""))]
        guide_slots = cn_slots[:2] or editable_slots[:2]
        slot_lines = []
        for idx, slot in enumerate(guide_slots, 1):
            current = slot.get("current_text") or "待替换文字"
            position = slot.get("position") or (primary_slots[idx - 1] if idx - 1 < len(primary_slots) else f"文字槽位 {idx}")
            style = slot.get("style") or "按参考图文字样式"
            slot_lines.append(f"- **{position}**:当前是「{current}」,样式:{style}")
        if not slot_lines:
            positions = primary_slots or hero_template.get("text_slot_positions") or ["右上角标题区第一行", "右上角标题区第二行"]
            slot_lines = [f"- **{p}**:请告诉我这里要替换成什么中文文案" for p in positions[:2]]
        lines = [
            "我看完商品图和参考模板图了,这次主图会直接套用参考图的排版和构图。",
            "",
            "### 商品识别",
            f"- **商品**:{info_obj.get('subcategory') or info_obj.get('category') or '童装商品'}",
            f"- **视觉感觉**:{info_obj.get('main_color') or '待确认'} / {info_obj.get('style') or '待确认'}",
            f"- **可用卖点文字**:{points}",
            "",
            "### 参考图会固定复用",
            f"- **版式/构图**:{hero_template.get('template_type') or '按参考图'};{hero_template.get('subject_arrangement') or ref_analysis.get('composition') or '主体关系按参考图'}",
            f"- **文字位置**:{'、'.join(map(str, hero_template.get('text_slot_positions') or [])) or '按参考图'}",
            f"- **文字密度**:{hero_template.get('text_slot_level') or '按参考图'}",
            f"- **背景规则**:{hero_template.get('background_constraints') or ref_analysis.get('background_type') or '按参考图'}",
            "",
            "### 请优先确认这几处图上中文",
            *slot_lines,
            "",
            "排版、布局、主体位置这些不需要你再确认,我会按参考图来。",
            "你可以直接回复要替换成的中文文案,例如:第一行:清凉一夏 第二行:舒适出街百搭。",
            "如果你暂时不想自己写,也可以直接回复「先给我推荐文案」。",
            "我会基于商品图、参考图的文字位置和当前卖点,用 AI 给你 3 组可直接上图的短文案建议。",
            "你可以直接指定文案,也可以先让我出建议后再选。",
        ]
        text = "\n".join(lines)
        _save_message(task_id, "assistant", text)
        return text
    type_map = {"detail": "详情页", "hero": "主图", "replica": "复刻"}

    prompt = KICKOFF_PROMPT.format(
        product_info=info,
        task_type=type_map.get(task.type, task.type),
        product_name=task.title or "",
        product_basic_info=settings.get("product_info", ""),
        layer=settings.get("floors_count", 4),
        image_size=settings.get("resolution", "2K"),
        platform=settings.get("platform", "淘宝"),
        design_req=settings.get("extra", ""),
        task_goal=_TASK_GOAL_MAP.get(task.type, "内容"),
        checklist_table=_CHECKLIST_MAP.get(task.type, _CHECKLIST_DETAIL),
    )
    text = await qwen_chat.chat(
        [{"role": "user", "content": prompt}],
        temperature=0.5,
        max_tokens=1200,
    )
    _save_message(task_id, "assistant", text)
    return text


def _should_generate_plans(task: Task) -> bool:
    return bool(task and task.status == "collecting" and not (task.plans_json or "").strip())


async def chat_stream(task_id: int, user_message: str) -> AsyncIterator[str]:
    task = await asyncio.to_thread(_get_task, task_id)
    if not task:
        yield f"[错误] 任务 {task_id} 不存在"
        return

    logger.info("[agent:T%d] ── chat ── status=%s | user: %s", task_id, task.status, user_message[:80])
    await asyncio.to_thread(_save_message, task_id, "user", user_message)

    # 平铺模式：任何用户消息都不走 LLM 追问，直接出方案（若还没生成）或短回复
    _settings_now = json.loads(task.settings or "{}")
    if task.type == "hero" and _settings_now.get("hero_flatlay_mode") == "only":
        if _should_generate_plans(task):
            logger.info("[agent:T%d] → 路径: 平铺模式 → 直接生成 A/B 方案", task_id)
            try:
                await generate_plans(task_id)
            except Exception as e:
                logger.error("[agent:T%d] generate_plans failed (flatlay path): %s", task_id, e)
                yield "方案生成遇到问题，请稍后重试。"
        # 方案已存在时静默返回（不追问），AgentChat 的选方案 UI 已在界面上
        return

    if _is_direct_copy_update(task, user_message):
        logger.info("[agent:T%d] → 路径: 文字直更", task_id)
        await asyncio.to_thread(_persist_template_copy, task_id, user_message)
        ack = _template_copy_ack(task_id, user_message)
        await asyncio.to_thread(_save_message, task_id, "assistant", ack)
        yield ack
        return

    if _is_template_copy_suggestion_intent(task, user_message):
        logger.info("[agent:T%d] → 路径: 文字建议生成", task_id)
        text = await _generate_template_copy_suggestions(task_id)
        _save_message(task_id, "assistant", text)
        yield text
        return

    if _is_template_generate_intent(task, user_message) and _template_generation_ready(task_id):
        logger.info("[agent:T%d] → 路径: 模板生成意图 → 自动确认方案", task_id)
        ack = _template_plan_ack()
        await asyncio.to_thread(_save_message, task_id, "assistant", ack)
        yield ack
        latest_task = await asyncio.to_thread(_get_task, task_id)
        if latest_task and _should_generate_plans(latest_task):
            try:
                await generate_plans(task_id)
            except Exception as e:
                logger.error("[agent:T%d] generate_plans failed (template path): %s", task_id, e)
                yield "方案生成遇到问题，请稍后重试。"
                return
            latest_task = await asyncio.to_thread(_get_task, task_id)
        if latest_task and latest_task.status == "planning":
            _auto_confirm_template_plan(task_id)
            _save_template_generation_message(task_id)
        return

    history = await asyncio.to_thread(_load_history, task_id, 20)
    logger.info("[agent:T%d] → 路径: LLM 对话 (history=%d)", task_id, len(history))
    messages = [{"role": "system", "content": _build_system_prompt(task)}, *history]

    buf = []
    async for chunk in qwen_chat.chat_stream(messages, max_tokens=1500, temperature=0.7):
        buf.append(chunk)
        yield chunk

    full = "".join(buf)
    logger.info("[agent:T%d] ← LLM 回复 (%d chars)", task_id, len(full))
    await asyncio.to_thread(_save_message, task_id, "assistant", full)

    latest_task = await asyncio.to_thread(_get_task, task_id)
    if not _should_generate_plans(latest_task):
        return
    logger.info("[agent:T%d] → 检查就绪度…", task_id)
    readiness = await check_readiness(task_id)
    logger.info("[agent:T%d] ← 就绪度: ready=%s completeness=%s missing=%s",
                task_id, readiness.get("ready"), readiness.get("completeness"), readiness.get("missing"))
    latest_task_check = await asyncio.to_thread(_get_task, task_id)
    if readiness.get("ready") and _should_generate_plans(latest_task_check):
        try:
            await generate_plans(task_id)
        except Exception as e:
            logger.error("[agent:T%d] generate_plans failed: %s", task_id, e)
            yield "方案生成遇到问题，请稍后重试。"


async def generate_plans(task_id: int, user_requirements: str = "") -> dict:
    """生成 3 风格方案并持久化,消息里用叮当风格 Markdown 呈现。
    前置:先走 check_readiness(),不 ready 则直接发"还差 X"的澄清消息,不进方案生成。
    """
    task = _get_task(task_id)
    if not task:
        raise ValueError(f"任务 {task_id} 不存在")
    logger.info("[agent:T%d] generate_plans called | status=%s type=%s", task_id, task.status, task.type)
    if task.status != "collecting":
        plans_obj = json.loads(task.plans_json or "{}") if (task.plans_json or "").strip() else {}
        logger.info("[agent:T%d] generate_plans: 已有方案，跳过 (status=%s)", task_id, task.status)
        return {"ready": bool(plans_obj.get("plans")), "plans": plans_obj.get("plans", [])}
    if (task.plans_json or "").strip():
        plans_obj = json.loads(task.plans_json or "{}")
        return {"ready": True, "plans": plans_obj.get("plans", [])}

    # === 平铺模式：根据表单已选的 hero_flatlay_plan 直接自动确认，跳过 A/B 选择 ===
    settings_tmp = json.loads(task.settings or "{}")
    if task.type == "hero" and settings_tmp.get("hero_flatlay_mode") == "only":
        plan_id = settings_tmp.get("hero_flatlay_plan", "A").upper()
        mode_label = "全挂拍图" if plan_id == "B" else "全平铺图"
        logger.info("[agent:T%d] generate_plans: 平铺模式 → 自动确认方案%s", task_id, plan_id)
        flatlay_plans = {
            "plans": [
                {
                    "id": "A",
                    "title": "全平铺图",
                    "subtitle": "俯拍/低角度，纯商品展示",
                    "style_desc": "商品整件平铺在浅色桌面，俯拍展示廓形、印花与面料，搭配细节和场景氛围图",
                    "floor_logic": "平铺主图 → 平铺细节特写 → 平铺场景氛围 → 平铺叠搭配色 → 平铺卖点",
                    "memory_point": "平整干净，一眼看全",
                    "recommended": plan_id == "A",
                },
                {
                    "id": "B",
                    "title": "全挂拍图",
                    "subtitle": "衣架悬挂，展示自然垂坠",
                    "style_desc": "商品挂在衣架上，正面+侧面展示版型垂坠感，搭配细节特写和居家氛围图",
                    "floor_logic": "挂拍正面 → 挂拍侧面 → 挂拍细节特写 → 挂拍全身 → 挂拍场景氛围",
                    "memory_point": "垂坠自然，还原真实穿感",
                    "recommended": plan_id == "B",
                },
            ]
        }
        with get_session() as s:
            t = s.get(Task, task_id)
            t.plans_json = json.dumps(flatlay_plans, ensure_ascii=False)
            t.plan_selected = plan_id
            t.status = "confirmed"
            s.add(t); s.commit()
        _save_message(task_id, "assistant", f"已自动确认**{mode_label}**，点击「开始生成」马上出图！")
        return {"ready": True, "plans": flatlay_plans["plans"]}

    # === 充分性 gate ===
    readiness = await check_readiness(task_id)
    if not readiness.get("ready"):
        _save_readiness_message(task_id, readiness)
        return {"ready": False, "readiness": readiness}

    info_text = task.product_info or "{}"
    settings = json.loads(task.settings or "{}")
    platform = settings.get("platform", "淘宝")
    n_floors = settings.get("floors_count", 4)
    ref_analysis = settings.get("reference_analysis") or {}
    history = _load_history(task_id, limit=30)
    history_str = "\n".join(f"{m['role']}: {m['content']}" for m in history[-8:])

    # 如果用户上传了参考图,用参考方案;模板驱动主图使用主图专属 2 方案
    use_reference_mode = bool(ref_analysis)
    hero_template = ref_analysis.get("hero_template") if isinstance(ref_analysis, dict) else None
    if task.type == "hero" and hero_template:
        system_prompt = PLAN_HERO_TEMPLATE_PROMPT
        _prompt_label = "HERO_TEMPLATE"
    elif task.type == "hero" and not use_reference_mode:
        system_prompt = PLAN_HERO_STYLES_PROMPT
        _prompt_label = "HERO_STYLES"
    else:
        system_prompt = _localize(PLAN_REFERENCE_PROMPT if use_reference_mode else PLAN_3_STYLES_PROMPT, task.type)
        _prompt_label = "REFERENCE" if use_reference_mode else "3_STYLES"
    logger.info("[agent:T%d] generate_plans: LLM 调用 prompt=%s platform=%s floors=%s", task_id, _prompt_label, platform, n_floors)

    user_blocks = [
        f"商品反推信息(JSON):\n{info_text}",
        f"目标平台:{platform}",
        f"楼层数:{n_floors}",
        f"主图专属配置:{json.dumps({k: settings.get(k) for k in ('hero_selling_points', 'hero_first_image_style', 'hero_model_requirement', 'hero_text_level', 'hero_visual_taboo') if settings.get(k)}, ensure_ascii=False)}",
        f"用户补充需求:{user_requirements or '无'}",
    ]
    if use_reference_mode:
        user_blocks.append(f"## 用户上传的参考图拆解(必须复用):\n{json.dumps(ref_analysis, ensure_ascii=False, indent=2)}")
    user_blocks.append(f"最近对话摘要:\n{history_str}")

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": "\n\n".join(user_blocks)},
    ]
    result = await qwen_chat.chat_json(messages, temperature=0.8, max_tokens=3500)
    plans = result.get("plans") if isinstance(result, dict) else None
    if not plans or len(plans) < 2:
        logger.error("[agent:T%d] generate_plans: 方案生成失败: %s", task_id, str(result)[:200])
        raise RuntimeError(f"方案生成失败: {result}")
    logger.info("[agent:T%d] generate_plans: 生成成功 → %s", task_id, [p.get("id") for p in plans])

    suggestions = await _generate_dynamic_suggestions(
        task,
        "planning",
        _suggestion_context(task, settings, history, plans_obj=result, extra={"user_requirements": user_requirements}),
    )
    _attach_suggestions(result, suggestions)

    with get_session() as s:
        t = s.get(Task, task_id)
        t.plans_json = json.dumps(result, ensure_ascii=False)
        t.status = "planning"
        s.add(t); s.commit()

    # 生成叮当风格的方案呈现消息
    expert = result.get("expert_suggestion") or {}
    rec_id = expert.get("recommended_id", "")
    if task.type == "hero" and hero_template:
        lines = ["收到!布局我会按参考图锁定,这里给您两套主图文字方案:", "", "## 主图文字方案对比", ""]
    else:
        lines = ["收到!基于产品信息,我来为您设计三套差异化的创意方案:", "", "## 🎨 创意方案对比", ""]

    for p in plans:
        pid = p.get("id")
        title = p.get("title", "")
        subtitle = p.get("subtitle", "")
        badge = " ⭐推荐" if p.get("recommended") or pid == rec_id else ""
        lines.append(f"### 方案{pid}:「{title}」{subtitle}{badge}")
        lines.append("")
        lines.append("| 维度 | 内容 |")
        lines.append("|------|------|")
        if task.type == "hero" and hero_template:
            lines.append(f"| **布局处理** | 按参考图锁定,不改版式和主体位置 |")
            lines.append(f"| **文字方案** | {p.get('hero_image_logic') or p.get('floor_logic') or p.get('template_usage') or p.get('style_desc','')} |")
            selling_points = p.get('selling_points') or []
            if isinstance(selling_points, list):
                selling_points = "、".join(map(str, selling_points))
            lines.append(f"| **图片文字** | {selling_points or p.get('memory_point','')} |")
            lines.append(f"| **文字样式** | {p.get('generation_constraints') or '文字位置和字重参考原图,只替换内容'} |")
        else:
            lines.append(f"| **视觉风格** | {p.get('style_desc','')} |")
            lines.append(f"| **楼层逻辑** | {p.get('floor_logic','')} |")
            lines.append(f"| **核心记忆点** | {p.get('memory_point','')} |")
            lines.append(f"| **适合场景** | {p.get('target_audience','')} |")
        lines.append("")

    if expert:
        lines.append("## 💡 专家建议")
        lines.append("")
        lines.append(f"**推荐选择**:方案{rec_id} ⭐")
        lines.append("")
        lines.append("理由:")
        for r in expert.get("reasons", []):
            lines.append(f"- {r}")
        lines.append("")

    if task.type == "hero" and hero_template:
        lines.append('请选择您倾向的文字方案(回复 **A / B**,或点击卡片"选它"按钮),也可以直接告诉我要改成哪句图上文字。')
    else:
        lines.append('请选择您倾向的方案(回复 **A / B / C**,或点击卡片"选它"按钮),或提出修改意见。')
    _save_message(task_id, "assistant", "\n".join(lines), meta={"plans": result})
    return result


async def adjust_plans(task_id: int, base_plan_id: str, feedback: str) -> dict:
    """以某个已有方案为基底,结合用户反馈重新产出 3 套(基底方案保留骨架,两套为差异化变体)。"""
    task = _get_task(task_id)
    if not task:
        raise ValueError(f"任务 {task_id} 不存在")
    plans_obj = json.loads(task.plans_json or "{}")
    base = next((p for p in plans_obj.get("plans", []) if p.get("id") == base_plan_id), None)
    if not base:
        raise ValueError(f"方案 {base_plan_id} 不存在")

    info_text = task.product_info or "{}"
    settings = json.loads(task.settings or "{}")
    platform = settings.get("platform", "淘宝")
    n_floors = settings.get("floors_count", 4)

    if task.type == "hero":
        adjust_prompt = PLAN_HERO_STYLES_PROMPT
    else:
        adjust_prompt = _localize(PLAN_3_STYLES_PROMPT, task.type)

    messages = [
        {"role": "system", "content": adjust_prompt},
        {"role": "user", "content": (
            f"商品反推信息:\n{info_text}\n\n"
            f"目标平台:{platform}\n楼层数:{n_floors}\n\n"
            f"## 用户基于方案「{base.get('title','')}」提出的调整要求:\n{feedback}\n\n"
            f"## 基底方案骨架(需沿用主思路,按用户反馈调整):\n"
            f"{json.dumps(base, ensure_ascii=False)}\n\n"
            f"请输出 3 套新方案:方案A 严格按用户反馈微调基底;方案B 在反馈基础上做更大胆的变体;"
            f"方案C 完全另起炉灶的差异化方向。严格返回之前约定的 JSON schema。"
        )},
    ]
    result = await qwen_chat.chat_json(messages, temperature=0.75, max_tokens=3500)
    plans = result.get("plans") if isinstance(result, dict) else None
    if not plans or len(plans) < 2:
        raise RuntimeError(f"方案微调失败: {result}")

    history = _load_history(task_id, limit=30)
    suggestions = await _generate_dynamic_suggestions(
        task,
        "plan_adjust",
        _suggestion_context(task, settings, history, plans_obj=result, extra={"base_plan": base, "feedback": feedback}),
    )
    _attach_suggestions(result, suggestions)

    with get_session() as s:
        t = s.get(Task, task_id)
        t.plans_json = json.dumps(result, ensure_ascii=False)
        t.status = "planning"
        t.plan_selected = None
        s.add(t); s.commit()

    expert = result.get("expert_suggestion") or {}
    rec_id = expert.get("recommended_id", "")
    lines = [f"好的,基于您对「{base.get('title','')}」的反馈,我重新调整了三套方案:", ""]
    lines.append(f"> 您的反馈:{feedback}")
    lines.append("")
    lines.append("## 🎨 微调后的方案")
    lines.append("")
    for p in plans:
        pid = p.get("id")
        title = p.get("title", "")
        subtitle = p.get("subtitle", "")
        badge = " ⭐推荐" if p.get("recommended") or pid == rec_id else ""
        lines.append(f"### 方案{pid}:「{title}」{subtitle}{badge}")
        lines.append("")
        lines.append(f"- **视觉风格**:{p.get('style_desc','')}")
        lines.append(f"- **楼层逻辑**:{p.get('floor_logic','')}")
        lines.append(f"- **记忆点**:{p.get('memory_point','')}")
        lines.append("")
    lines.append("请选择 A / B / C,或继续提出调整意见。")
    _save_message(task_id, "assistant", "\n".join(lines), meta={"plans": result, "adjusted_from": base_plan_id, "feedback": feedback})
    return result


def confirm_plan(task_id: int, plan_id: str) -> Task:
    logger.info("[agent:T%d] confirm_plan: 选择方案 %s", task_id, plan_id.upper())
    with get_session() as s:
        t = s.get(Task, task_id)
        if not t:
            raise ValueError(f"任务 {task_id} 不存在")
        t.plan_selected = plan_id.upper()
        t.status = "confirmed"
        s.add(t); s.commit(); s.refresh(t)

    _save_message(task_id, "user", f"{plan_id.lower()}")
    settings = json.loads(t.settings or "{}")
    ref_analysis = settings.get("reference_analysis") or {}
    is_flatlay = t.type == "hero" and settings.get("hero_flatlay_mode") == "only"
    is_template_hero = t.type == "hero" and settings.get("hero_mode") == "template_reference" and isinstance(ref_analysis, dict) and ref_analysis.get("hero_template")
    label = "全平铺图" if plan_id.upper() == "A" else "全挂拍图"
    if is_flatlay:
        _save_message(task_id, "assistant", f"好的，选择{label}，马上规划楼层开始生成！")
    elif is_template_hero:
        _save_message(task_id, "assistant", f"已确认方案{plan_id.upper()},正在按参考图布局规划主图文字…")
    else:
        _save_message(task_id, "assistant", f"已确认方案{plan_id.upper()},正在为您规划楼层细节…")
    return t


async def narrate_floor_plan(task_id: int) -> str:
    """在生成前,输出叮当风格的楼层规划说明。"""
    task = _get_task(task_id)
    if not task:
        return ""
    info = task.product_info or "{}"
    plans_obj = json.loads(task.plans_json or "{}")
    selected = task.plan_selected or "A"
    plan = next((p for p in plans_obj.get("plans", []) if p.get("id") == selected), {})
    settings = json.loads(task.settings or "{}")

    with get_session() as s:
        floors = s.exec(select(Floor).where(Floor.task_id == task_id).order_by(Floor.order)).all()

    is_flatlay = settings.get("hero_flatlay_mode") == "only"
    if task.type == "hero" and settings.get("hero_mode") == "template_reference":
        platform = settings.get("platform", "淘宝")
        count = len(floors) or int(settings.get("floors_count", 3) or 3)

        # 平铺模式：输出简洁的楼层列表，不展示完整 prompt 文字
        if is_flatlay:
            plan_label = "全挂拍图" if selected == "B" else "全平铺图"
            lines = [f"已为{platform}平台规划 **{count}** 张{plan_label}，正在生成中…\n"]
            for f in floors:
                lines.append(f"- **{f.name}**（{f.aspect_ratio}）")
            full = "\n".join(lines)
            _save_message(task_id, "assistant", full)
            return full

        goal = "主图"
        intro = f"基于「方案{selected}·{plan.get('title','')}」,为{platform}平台规划的 {count} 张{goal}:\n\n"
        lines = []
        for f in floors:
            prompt = (f.prompt or "").split("\n[META]", 1)[0].strip()
            brief = prompt[:120] + ("…" if len(prompt) > 120 else "")
            lines.append(f"{f.name}: {f.aspect_ratio}, {brief}")
        if not lines:
            lines.append("主图将按参考图布局生成,比例以任务设置为准。")
        full = intro + "\n".join(lines) + "\n\n你已确认该方案,系统正在按参考图布局生成主图,只替换商品和图片文字…"
        _save_message(task_id, "assistant", full)
        return full

    n_floors = len(floors) or settings.get("floors_count", 4)
    prompt = _localize(FLOOR_PLAN_PROMPT, task.type).format(
        plan_title=plan.get("title", ""),
        plan_style=plan.get("style_desc", ""),
        plan_color=plan.get("color_scheme", ""),
        product_info=info,
        n_floors=n_floors,
    )
    text = await qwen_chat.chat(
        [{"role": "user", "content": prompt}],
        temperature=0.6,
        max_tokens=1200,
    )
    goal = _TASK_GOAL_MAP.get(task.type, "内容")
    intro = f"基于「方案{selected}·{plan.get('title','')}」,为{settings.get('platform','淘宝')}平台设计的 {n_floors} 张{goal}:\n\n"
    full = intro + text + "\n\n你已确认该方案,系统正在继续生成…"
    _save_message(task_id, "assistant", full)
    return full


async def narrate_generation_summary(task_id: int) -> str:
    """生成完毕后,输出叮当风格的完成总结。"""
    task = _get_task(task_id)
    if not task:
        return ""
    info = json.loads(task.product_info or "{}")
    settings = json.loads(task.settings or "{}")

    with get_session() as s:
        floors = s.exec(select(Floor).where(Floor.task_id == task_id).order_by(Floor.order)).all()
        floor_ids = [f.id for f in floors]
        variants = s.exec(select(Variant).where(Variant.floor_id.in_(floor_ids))).all() if floor_ids else []

    # 平铺/挂拍模式：直接输出固定完成消息，不调 Qwen，避免幻觉内容
    is_flatlay = task.type == "hero" and settings.get("hero_flatlay_mode") == "only"
    if is_flatlay:
        subcategory = info.get("subcategory") or info.get("category") or "商品"
        plan_id = settings.get("hero_flatlay_plan", "A").upper()
        mode_label = "挂拍图" if plan_id == "B" else "平铺图"
        ok_count = sum(1 for v in variants if v.is_current and v.image_url)
        text = f"✅ **{subcategory}**的 {ok_count} 张{mode_label}已全部生成完成！\n\n点击各张图片可查看大图，也可以对单张点「重新生成」。"
        _save_message(task_id, "assistant", text)
        return text

    floors_info_lines = []
    for f in floors:
        current = next((v for v in variants if v.floor_id == f.id and v.is_current), None)
        review = (_safe_load_json(current.quality_json, {}) or {}).get("review") if current else None
        review_text = f",点评:{review.get('overall', {}).get('summary', '')[:80]}" if isinstance(review, dict) else ""
        floors_info_lines.append(f"- L{f.order + 1}({f.name}):比例 {f.aspect_ratio},prompt: {(f.prompt or '')[:120]}{review_text}")
    floors_info = "\n".join(floors_info_lines)

    prompt = _localize(GENERATION_SUMMARY_PROMPT, task.type).format(
        category=info.get("subcategory") or info.get("category", "商品"),
        platform=settings.get("platform", "淘宝"),
        n_floors=len(floors),
        floors_info=floors_info,
    )
    text = await qwen_chat.chat(
        [{"role": "user", "content": prompt}],
        temperature=0.5,
        max_tokens=1500,
    )
    suggestions = await _generate_dynamic_suggestions(
        task,
        "post_generation_summary",
        _suggestion_context(task, settings, _load_history(task_id, limit=20), floors=floors, variants=variants),
    )
    _save_message(task_id, "assistant", text, meta={"dynamic_suggestions": suggestions} if suggestions else None)
    return text
