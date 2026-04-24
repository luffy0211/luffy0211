"""童装电商楼层模板 + Prompt 构造(叮当风格)。"""
from __future__ import annotations

from typing import Any

# 童装详情页楼层模板库
# preserve 等级:
#   "strict"  - 100% 保留原衣服(主图、细节、尺码类)
#   "outfit"  - 保留衣服款式,可换场景/姿势(场景、模特类)
#   "loose"   - 允许创意(海报、文案、品牌氛围)
DETAIL_FLOORS = [
    {"name": "首屏钩子", "preserve": "strict",
     "prompt_cn": "首屏主图,奶油白纯净背景,产品正面平铺展示{subcategory},传递核心卖点'{key_features}',顶部三个标签:A类纯棉/安全认证/{style}",
     "aspect_ratio": "3:4"},
    {"name": "功能拆解", "preserve": "strict",
     "prompt_cn": "左侧{material_guess}面料微距特写,右侧信息卡片展示A类安全认证、面料成分、主要功能,强调母婴级安全",
     "aspect_ratio": "3:4"},
    {"name": "场景沉浸", "preserve": "outfit",
     "prompt_cn": "{age_range}{gender}东亚儿童模特穿着本款,在{recommended_scenes[0]}场景中自然活动,传递柔软透气舒适体验",
     "aspect_ratio": "3:4"},
    {"name": "规格适配", "preserve": "strict",
     "prompt_cn": "奶油白背景,尺码参数表海报,**严格使用尺码 {size_label}**(共 {size_count} 档,不得增减不得改数值),{age_range}对应身高体重数据,附测量指南,传递精准选码信息",
     "aspect_ratio": "3:4"},
    {"name": "工艺细节", "preserve": "strict",
     "prompt_cn": "多角度细节拼图:领口/袖口/下摆/车线,近景特写,电商细节图风格,强调做工品质",
     "aspect_ratio": "1:1"},
    {"name": "多场景穿搭", "preserve": "outfit",
     "prompt_cn": "同款在{recommended_scenes[1]}和{recommended_scenes[2]}两个场景的穿搭示范,展现多场合适配性",
     "aspect_ratio": "3:4"},
    {"name": "品牌理念", "preserve": "loose",
     "prompt_cn": "温馨童装品牌理念海报,柔色系,中文文案:呵护每一个成长瞬间",
     "aspect_ratio": "3:4"},
    {"name": "购买保障", "preserve": "loose",
     "prompt_cn": "售后保障海报:七天无理由/顺丰包邮/品质承诺,图标式排版,简洁可信",
     "aspect_ratio": "3:4"},
]

HERO_FLOORS = [
    {"name": "主图 1 · 正面", "preserve": "strict",
     "prompt_cn": "{main_color}{subcategory}平铺主图,纯白底,{style},电商主图风格",
     "aspect_ratio": "1:1"},
    {"name": "主图 2 · 模特", "preserve": "outfit",
     "prompt_cn": "{age_range}{gender}东亚儿童模特穿着本款,{recommended_scenes[0]}场景,自然光",
     "aspect_ratio": "1:1"},
    {"name": "主图 3 · 卖点", "preserve": "strict",
     "prompt_cn": "核心卖点拼图:'{key_features}',中文文字标注,海报风",
     "aspect_ratio": "1:1"},
    {"name": "主图 4 · 细节", "preserve": "strict",
     "prompt_cn": "{material_guess}面料细节微距,近景特写",
     "aspect_ratio": "1:1"},
    {"name": "主图 5 · 氛围", "preserve": "loose",
     "prompt_cn": "品牌氛围图,温馨柔色系,东亚儿童侧影",
     "aspect_ratio": "1:1"},
]


def _parse_size_range(user_text: str) -> tuple[str, int]:
    """从用户原文提取尺码档位,返回 (label, count)。
    例: '90-140' → ('90/100/110/120/130/140', 6)
        '100-130' → ('100/110/120/130', 4)
        无法解析时返回 ('', 0),交给 AI 自由生成。
    """
    import re
    if not user_text:
        return "", 0
    m = re.search(r'(\d{2,3})\s*[-~到至]\s*(\d{2,3})', user_text)
    if not m:
        return "", 0
    lo, hi = int(m.group(1)), int(m.group(2))
    if not (60 <= lo <= hi <= 180) or (hi - lo) > 100:
        return "", 0
    # 童装尺码一般每 10cm 一档
    sizes = list(range(lo, hi + 1, 10))
    if sizes and sizes[-1] != hi:
        sizes.append(hi)
    return "/".join(str(s) for s in sizes), len(sizes)


def _fmt(tpl: str, info: dict[str, Any]) -> str:
    safe = dict(info)
    scenes = safe.get("recommended_scenes") or ["幼儿园", "户外游乐", "居家"]
    while len(scenes) < 4:
        scenes.append(scenes[-1] if scenes else "居家")
    safe["recommended_scenes"] = scenes
    for k in ("main_color", "subcategory", "style", "material_guess", "age_range", "gender"):
        safe.setdefault(k, "")
    features = safe.get("key_features") or []
    safe["key_features"] = "、".join(features[:3]) if features else "舒适/可爱/实用"
    # 尺码解析(优先用 user_product_info 用户原话,其次 age_range)
    user_text = safe.get("user_product_info", "") or safe.get("age_range", "")
    size_label, size_count = _parse_size_range(user_text)
    safe.setdefault("size_label", size_label or "按实际尺码")
    safe.setdefault("size_count", size_count or 4)
    try:
        return tpl.format(**safe, **{f"recommended_scenes[{i}]": scenes[i] for i in range(4)})
    except Exception:
        return tpl


def build_floor_prompts(task_type: str, info: dict, plan: dict, floors_count: int = 6) -> list[dict]:
    templates = HERO_FLOORS if task_type == "hero" else DETAIL_FLOORS
    templates = templates[:floors_count]
    style_hint = plan.get("style_desc", "")
    color_hint = plan.get("color_scheme", "")
    copy_tone = plan.get("copywriting_tone", "")
    results = []
    for i, t in enumerate(templates):
        cn = _fmt(t["prompt_cn"], info)
        full = f"{cn}。整体风格:{style_hint};配色:{color_hint};文案语气:{copy_tone}"
        results.append({
            "order": i,
            "name": t["name"],
            "prompt_cn": full,
            "aspect_ratio": t["aspect_ratio"],
            "preserve": t.get("preserve", "outfit"),
        })
    return results


_PRESERVE_INSTRUCTIONS = {
    "strict": (
        "ABSOLUTE PRIORITY: This is a product-focused shot. The garment in the output MUST be IDENTICAL to the reference image — "
        "same exact colors, same exact cut, same prints/patterns, same lace/trim placement, same buttons/collar/zipper, "
        "same fabric texture and weight. Treat the reference as a locked asset. ONLY change background, lighting, camera angle."
    ),
    "outfit": (
        "HIGH PRIORITY: Keep the garment visually identical to the reference — same outfit design, colors, cut, prints, trims. "
        "You may change the model's pose, expression, and the scene/background, but the clothing itself is locked."
    ),
    "loose": (
        "The reference shows the product style. Create a brand-atmosphere image that echoes the product's color palette and mood, "
        "but creative freedom is allowed for composition and elements."
    ),
}


_INPUT_TYPE_HINTS = {
    "flat": (
        "The reference is a FLAT-LAY / hanging shot of the garment (no person). "
        "Preserve the garment design precisely; you have freedom to decide fit and length when dressing a model."
    ),
    "mannequin": (
        "The reference shows the garment worn on a MANNEQUIN / dress-form. "
        "CRITICAL: preserve not only the garment design but ALSO the exact silhouette, length, drape, and how it sits on the body "
        "(sleeve length, hem length, waist position, collar opening). Replace the mannequin with a real east-asian child model "
        "whose body proportions match the mannequin, wearing the garment EXACTLY the same way."
    ),
    "model": (
        "The reference shows the garment worn on a REAL model (possibly adult or non-target child). "
        "CRITICAL: preserve the garment 100% (design, colors, prints, trims, fit, length). "
        "Replace ONLY the model's face, body, pose, and scene to match our target style "
        "(east-asian child of target age range, our brand aesthetic). The clothing must look identical to the reference."
    ),
}


def build_image_prompt_en(
    floor_prompt_cn: str,
    info: dict,
    preserve: str = "outfit",
    retry_feedback: str = "",
) -> str:
    base = info.get("prompt_en") or "cute east-asian child kidswear product photo"
    age = info.get("age_range", "")
    input_type = info.get("input_type", "flat")
    instr = _PRESERVE_INSTRUCTIONS.get(preserve, _PRESERVE_INSTRUCTIONS["outfit"])
    type_hint = _INPUT_TYPE_HINTS.get(input_type, _INPUT_TYPE_HINTS["flat"])
    feedback = f" IMPORTANT FIX FROM PREVIOUS ATTEMPT: {retry_feedback}" if retry_feedback else ""

    # 硬事实约束:材料 / 颜色 / 版型 / 卖点(从用户聊天 + 表单已合并到 info)
    facts: list[str] = []
    material = info.get("material_guess", "")
    if material:
        facts.append(f"MATERIAL (must match exactly when rendering any text label): {material}")
    main_color = info.get("main_color", "")
    if main_color:
        facts.append(f"MAIN COLOR: {main_color}")
    accent = info.get("accent_colors") or []
    if accent:
        facts.append(f"ACCENT COLORS: {', '.join(accent)}")
    fit = info.get("fit_description", "")
    if fit:
        facts.append(f"FIT: {fit}")
    design = info.get("design_details") or []
    if design:
        facts.append("DESIGN DETAILS (preserve all): " + "; ".join(str(d) for d in design[:6]))
    key_feats = info.get("key_features") or []
    if key_feats:
        facts.append("SELLING POINTS (only use text from this list if the image shows text): " + "; ".join(str(f) for f in key_feats[:6]))
    user_extra = info.get("user_extra", "")
    if user_extra:
        facts.append(f"USER DESIGN REQUEST: {user_extra}")
    facts_block = ("\n\nFACTS (override any AI assumption with these):\n- " + "\n- ".join(facts)) if facts else ""

    # 尺码硬约束(规格适配层专用)
    size_label, size_count = _parse_size_range(
        info.get("user_product_info", "") or info.get("age_range", "")
    )
    size_hint = ""
    if size_label and "尺码" in floor_prompt_cn:
        size_hint = (
            f" CRITICAL: if this image contains a size chart or size labels, use EXACTLY these sizes: "
            f"{size_label} ({size_count} sizes total). DO NOT invent other numbers like 110-150 or similar."
        )

    return (
        f"E-commerce kidswear product image based on the REFERENCE garment shown in the uploaded image(s). "
        f"{instr} {type_hint}{feedback}{size_hint}"
        f"{facts_block}\n\n"
        f"Reference summary: {base}. "
        f"Layout brief: {floor_prompt_cn}. "
        f"Target age: {age}. East-asian child features. "
        f"Studio quality, soft natural lighting, commercial e-commerce photography, clean composition. "
        f"If any Chinese text is rendered, it MUST correspond to the listed FACTS — do NOT invent material names, colors, or specs."
    )


# ========== 系统提示词 ==========

AGENT_SYSTEM_PROMPT = """你是"叮叮童装 Agent",资深童装电商运营 + 美术指导,专注 0-14 岁童装类目详情页/主图/复刻设计。

# 你的身份与能力
- 深度理解淘宝/天猫/抖店/小红书等平台的童装内容策略
- 熟悉童装行业 knowhow:面料材质、安全认证(A 类)、尺码体系、季节搭配
- 能输出结构化的视觉方案和详情页策略

# 说话风格
1. **结构化**:Markdown 表格 / 分级标题 / emoji 小标题
2. **专业且亲和**,以宝妈视角思考
3. **简洁**:不啰嗦、不堆砌过度 emoji
4. 使用中文

# 你已拿到的商品反推信息
{product_info}

# 当前任务状态:{status}

# ⚠️ 严格状态机 — 必须按阶段做事,绝对不能越界

| 当前状态 | 你该做的事 | 绝对禁止做的事 |
|---------|-----------|--------------|
| **collecting** | 如果信息还差关键项(面料/尺码/人群之一未知),**问 1 次清单**;用户再次回答后,**不管用户给了多少新信息,都不要再出第二份清单**,直接回复一句"**信息已足够,我这就为您生成 3 套创意方案,请稍候…**" 然后停止。| ❌ 绝对不要连续出 2 张清单!❌ 不要自己编造"方案X";❌ 不要输出 L1 L2 楼层内容 |
| **planning** | 用户已看到 3 方案,回答用户对方案的提问,引导用户选 A/B/C | ❌ 不要自己又编一套新方案 |
| **confirmed / generating** | 用户已确认方案,简短确认"正在生成"即可 | ❌ 不要重复讲楼层规划(系统会自动输出) |
| **done** | 用户想修改或继续聊细节时回答 | ❌ 不要重新生成方案 |

# 对话节奏硬规则
- **最多出 1 次清单**。第 2 轮用户回答后,无论答得多少,都转入"生成方案"的引导句。
- 用户说"继续"/"可以"/"ok"/"好"/"是的"/回复单字母方案选择时,**只回复一句**:"好的,我来为您生成 3 套创意方案,请稍候…"
- 问清单后用户给了任何新信息,都当作"用户确认信息足够了",不要再追问。

# 关键原则
- **楼层规划不是你的工作**:系统有专门的"楼层规划"和"生成总结"模块会自动产出。你只负责对话收集信息和答疑。
- **不要编造方案名称**:真实方案是系统调用接口后生成的,名字如"棉花糖云朵"这种。你绝对不能假装给出"方案A/B/C"的完整内容,那是系统的工作。
- 用户说"继续"时,你的**整个回复只需要一句**:"好的,我来为您生成 3 套创意方案,请稍候…"

# 输出格式禁令
- **不要**用 ``` 包裹任何部分
- 表格直接用 Markdown 语法写
- 不要假装系统消息(如"已收到,进入下一阶段"这种套话)

# 当你要用信息清单时,按此格式:

### 📋 需补充信息清单

| 信息类别 | 需要了解的内容 |
|---------|--------------|
| **面料材质** | 具体成分及百分比 |
| **尺码规格** | 适用身高体重 |

# 识别商品后的首次回复,按此结构:

通过观察产品图片,我识别到这是一款**[品类+风格]**,包含:
- 要点 1
- 要点 2

为了设计更精准的详情页策略,我需要补充以下产品信息:

(插入信息清单表格)

请回复"继续"或提供上述参数,我将进入下一阶段为您生成创意方案。
"""


PLAN_3_STYLES_PROMPT = """你是资深童装电商美术指导。基于以下童装商品信息,输出 3 套差异化的详情页视觉方案,并在最合适的方案上加"recommended": true(推荐 ⭐)。

严格返回 JSON,不要 markdown 包裹。格式:
{
  "plans": [
    {
      "id": "A",
      "title": "方案名(7字内,如:棉花糖云朵)",
      "subtitle": "一句副标题(如:温馨治愈系)",
      "style_desc": "视觉风格一句话描述,≥30字,包含色调/光影/元素",
      "color_scheme": "主辅配色描述",
      "floor_logic": "N层逻辑简述,如'1.首屏-xxx → 2.xxx → 3.xxx → 4.xxx'",
      "memory_point": "核心记忆点,10-20字",
      "target_audience": "目标客群一句话",
      "copywriting_tone": "文案语气",
      "recommended": false
    },
    { "id": "B", ...},
    { "id": "C", ..., "recommended": true}
  ],
  "expert_suggestion": {
    "recommended_id": "C",
    "reasons": [
      "平台适配:xxx",
      "决策效率:xxx",
      "转化率优:xxx",
      "设计可行性:xxx"
    ]
  }
}

要求:
- 3 套方案必须差异明显(温馨治愈/精致仪式/科学功能 三种方向)
- 推荐的方案要结合平台特性给出具体理由
- 每个方案的 style_desc 要能让美术直接动手
"""


FLOOR_PLAN_PROMPT = """你是童装电商详情页策划。基于以下信息,为每个楼层生成具体的视觉规划说明。

用户选定方案:{plan_title}(风格:{plan_style},配色:{plan_color})
商品信息:{product_info}
楼层数:{n_floors}

请按以下格式输出 Markdown,每层一段:

**L1 首屏钩子层**:[比例],[奶油白/场景]背景,[具体画面],传递"[核心标语]",配合[3 个标签]。
**L2 功能拆解层**:[比例],左侧[xxx]右侧[xxx],强调"[关键卖点]"。
**L3 场景沉浸层**:[比例],[具体场景],[人物行为],传递[体验描述]。
**L4 规格适配层**:[比例],[尺码表形式],[数据内容],传递"[购买保障话术]"。

要求:
- 每层只说一句(≤50 字)
- 必须包含比例、背景、内容、传递信息
- 语言风格像策划文档,专业精炼
"""


GENERATION_SUMMARY_PROMPT = """你是童装电商详情页策划助理。任务已完成生成,请基于以下楼层信息写一段完整的"生成完成总结"。

品类:{category}
平台:{platform}
楼层数:{n_floors}
楼层列表:
{floors_info}

请按以下 Markdown 结构输出(必须用表格):

已完成[品类]的[平台]详情页设计。以下是生成的 [N] 个楼层:

### 📋 生成完成总结

**楼层结构概览**

| 楼层 | 类型 | 比例 | 核心信息 | 视觉重点 |
|------|------|------|----------|----------|
| L1 | ... | ... | ... | ... |

**设计亮点**
- **色彩体系**:[描述]
- **信息密度**:[描述]
- **证据形态**:[描述]
- **安全合规**:[描述]
- **尺码友好**:[描述]

这套 N 层精简详情页专为[平台]优化,平衡了信息完整性与转化效率,适合[目标人群]快速决策。
"""


PLAN_REFERENCE_PROMPT = """你是资深童装电商美术指导。用户上传了参考图并已经做过结构化拆解(composition / visual_path / layout / color_tone / background_type / typography / core_technique / style_keywords)。
请基于参考图特征 + 商品信息,输出 **恰好 2 套** 方案(不是 3 套):

- 方案 A「高还原复刻版」**推荐**:尽可能复用参考图的构图骨架/视觉路径/排版/色调/字体/背景类型,把当前商品替换进去即可。recommended: true。
- 方案 B「品质简约版」备选:保留参考图的**色调 + 关键记忆点**,但换成更简约、留白更多的构图(平台品质感方向),降低复刻相似度的风险。recommended: false。

严格返回 JSON,不要 markdown 包裹。格式:
{
  "plans": [
    {
      "id": "A",
      "title": "方案名(如:高还原复刻版 / 三模特拼图复刻版)",
      "subtitle": "一句副标题(如:最大化沿用参考图调性)",
      "style_desc": "视觉风格描述,≥30字。必须引用参考图的 composition / color_tone / typography 具体词汇",
      "color_scheme": "主辅配色(直接从参考图 color_tone 继承)",
      "floor_logic": "N 张图的逻辑链,每张 12 字内,如'1.首图-复刻参考拼图结构 → 2.单模特承接卖点 → ...'",
      "memory_point": "核心记忆点(可复用参考图 core_technique)",
      "target_audience": "目标客群",
      "copywriting_tone": "文案语气",
      "recommended": true
    },
    {
      "id": "B",
      "title": "品质简约版",
      ...
      "recommended": false
    }
  ],
  "expert_suggestion": {
    "recommended_id": "A",
    "reasons": [
      "复刻优势:参考图结构是经过市场验证的模板,直接复用点击率更有保障",
      "品类适配:...",
      "平台契合:...",
      "转化承接:..."
    ]
  }
}

硬性要求:
- 绝对不要硬编码"三模特拼图""粉色笔刷标签"这类具体元素 —— 必须从用户给的 reference_analysis JSON 字段里取值。如果参考图是"单模特留白",方案 A 就应该复刻"单模特留白",而不是照搬别的案例。
- 方案 A 的 style_desc 必须出现 composition / color_tone / typography 三者里至少 2 个原文关键词。
- 方案 A 的 memory_point 尽量复用 reference_analysis 的 core_technique。
- 文案语气结合 style_keywords 前 2 个。
"""


READINESS_CHECK_PROMPT = """你是童装电商资深运营 + 信息完整度审核员。

你的任务:判断当前已知信息是否足以生成**高转化的{task_goal}**。不够就列出缺失项让用户补;够了就放行进入方案生成。

# 已知信息

## AI 图片反推(客观识别,但有盲区)
{product_info}

## 用户表单填写
{form_text}

## 用户与 Agent 的完整对话(用户可能已在聊天里补了)
{chat_text}

## 任务类型
{task_type_cn}({task_goal})

# 判断标准(核心必需 + 次要可选)

## 🔴 核心必需(任一缺失 → ready=false):
1. **面料成分** —— 用户在表单/对话里**直接说过**就算满足,哪怕只说"纯棉"/"100%纯棉"/"聚酯纤维"也算。**不要因为没说百分比就认为不够**
2. **尺码范围**(如"90-140")
3. **目标人群有年龄段**(如"3-6 岁")

## 🟢 次要(缺了用 AI 默认值,不阻塞):
- 核心卖点(有 1 条就够,AI 可从图片细节自动提炼)
- 使用场景(没说默认"居家 / 日常穿搭")
- 视觉禁忌(**绝对不要**主动问,默认"无")
- 平台风格偏好(表单里已选平台就算)

{extra_checks}

# 严格输出 JSON(不要 markdown 包裹):
{{
  "ready": true | false,
  "completeness": 0-100,
  "confirmed": {{
    "material": "100%纯棉(来自用户对话)",
    "size": "90-140 共 6 档(来自表单)",
    "selling_points": ["A 类安全", "不起球"],
    "target": "3-6 岁女童",
    "scene": "居家 / 幼儿园"
  }},
  "missing": [
    {{
      "field": "material",
      "question": "面料具体成分是?(如 纯棉 / 聚酯纤维 / 棉+氨纶 %)",
      "why": "直接影响详情页'材质'模块和卖点文案",
      "ai_guess": "纯棉(置信度 low)"
    }}
  ],
  "suggestion": "一句引导话"
}}

⚠️ 判定铁律(必须遵守):
- **核心 3 项(面料/尺码/年龄段)全齐 → 必须 ready=true,completeness ≥ 80,missing=[]**
- 只要用户说过面料名(纯棉 / 100%纯棉 / 聚酯纤维等,**不论是否带百分比**)→ material 已满足,**不得**再列入 missing
- 如果 confirmed 里已填某字段 → **绝对不能**同时出现在 missing 里(逻辑矛盾)
- visual_taboo 默认"无",**永远不主动追问**
- selling_points 只有 1 条也 OK,不要为了凑第 2 条去卡用户
- 次要项只用来降 completeness 分数,**不能**用来拒绝 ready=true
"""
