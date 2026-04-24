"""Agent 对话编排:状态机 + Qwen 流式 (叮当风格)。"""
from __future__ import annotations

import json
from typing import AsyncIterator, Optional

from sqlmodel import select

from services_v2 import qwen_chat
from services_v2.db import Floor, Message, Task, Variant, get_session
from services_v2.prompt_builder import (
    AGENT_SYSTEM_PROMPT,
    PLAN_3_STYLES_PROMPT,
    PLAN_REFERENCE_PROMPT,
    PLAN_HERO_TEMPLATE_PROMPT,
    FLOOR_PLAN_PROMPT,
    GENERATION_SUMMARY_PROMPT,
    READINESS_CHECK_PROMPT,
)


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


def _build_system_prompt(task: Task) -> str:
    info = task.product_info or "{}"
    return _localize(AGENT_SYSTEM_PROMPT.format(product_info=info, status=task.status), task.type)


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
    if task.type == "hero" and settings.get("hero_mode") == "template_reference":
        ref_analysis = settings.get("reference_analysis") or {}
        if isinstance(ref_analysis, dict) and ref_analysis.get("hero_template"):
            return {"ready": True, "completeness": 90, "confirmed": {"template": "参考图模板已拆解", "platform": settings.get("platform", "淘宝")}, "missing": [], "suggestion": "可直接基于模板生成主图方案"}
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
    info = task.product_info or "{}"
    settings = json.loads(task.settings or "{}")
    ref_analysis = settings.get("reference_analysis") or {}
    hero_template = ref_analysis.get("hero_template") if isinstance(ref_analysis, dict) else None
    if task.type == "hero" and settings.get("hero_mode") == "template_reference" and hero_template:
        info_obj = json.loads(info or "{}")
        points = settings.get("hero_selling_points") or "、".join(map(str, (info_obj.get("key_features") or [])[:2])) or "待确认"
        lines = [
            "通过商品图和参考图,我已经先拆出了主图模板:",
            "",
            "### 商品识别",
            f"- **品类**:{info_obj.get('subcategory') or info_obj.get('category') or '童装商品'}",
            f"- **主色/风格**:{info_obj.get('main_color') or '待确认'} / {info_obj.get('style') or '待确认'}",
            f"- **可用卖点**:{points}",
            "",
            "### 参考图模板",
            f"- **模板类型**:{hero_template.get('template_type') or '未识别'}",
            f"- **主体结构**:{hero_template.get('subject_arrangement') or ref_analysis.get('composition') or '未识别'}",
            f"- **文字槽位**:{hero_template.get('text_slot_level') or '少字'} / {'、'.join(map(str, hero_template.get('text_slot_positions') or [])) or '按参考图'}",
            f"- **背景约束**:{hero_template.get('background_constraints') or ref_analysis.get('background_type') or '按参考图'}",
            "",
            "我会优先按这个模板来做主图,不是按详情页逻辑发散。",
            "如果核心卖点或禁区需要调整,请直接告诉我;否则回复「继续」,我就基于模板生成主图方案。",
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


async def chat_stream(task_id: int, user_message: str) -> AsyncIterator[str]:
    task = _get_task(task_id)
    if not task:
        yield f"[错误] 任务 {task_id} 不存在"
        return

    _save_message(task_id, "user", user_message)
    history = _load_history(task_id, limit=20)
    messages = [{"role": "system", "content": _build_system_prompt(task)}, *history]

    buf = []
    async for chunk in qwen_chat.chat_stream(messages, max_tokens=1500, temperature=0.7):
        buf.append(chunk)
        yield chunk

    full = "".join(buf)
    _save_message(task_id, "assistant", full)


async def generate_plans(task_id: int, user_requirements: str = "") -> dict:
    """生成 3 风格方案并持久化,消息里用叮当风格 Markdown 呈现。
    前置:先走 check_readiness(),不 ready 则直接发"还差 X"的澄清消息,不进方案生成。
    """
    task = _get_task(task_id)
    if not task:
        raise ValueError(f"任务 {task_id} 不存在")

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
    else:
        system_prompt = _localize(PLAN_REFERENCE_PROMPT if use_reference_mode else PLAN_3_STYLES_PROMPT, task.type)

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
        raise RuntimeError(f"方案生成失败: {result}")

    with get_session() as s:
        t = s.get(Task, task_id)
        t.plans_json = json.dumps(result, ensure_ascii=False)
        t.status = "planning"
        s.add(t); s.commit()

    # 生成叮当风格的方案呈现消息
    expert = result.get("expert_suggestion") or {}
    rec_id = expert.get("recommended_id", "")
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

    messages = [
        {"role": "system", "content": _localize(PLAN_3_STYLES_PROMPT, task.type)},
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
    with get_session() as s:
        t = s.get(Task, task_id)
        if not t:
            raise ValueError(f"任务 {task_id} 不存在")
        t.plan_selected = plan_id.upper()
        t.status = "confirmed"
        s.add(t); s.commit(); s.refresh(t)

    _save_message(task_id, "user", f"{plan_id.lower()}")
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
    n_floors = settings.get("floors_count", 4)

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

    floors_info_lines = []
    for f in floors:
        floors_info_lines.append(f"- L{f.order + 1}({f.name}):比例 {f.aspect_ratio},prompt: {(f.prompt or '')[:120]}")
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
    _save_message(task_id, "assistant", text)
    return text
