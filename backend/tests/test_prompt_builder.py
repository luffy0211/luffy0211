"""Unit tests for services_v2/prompt_builder.py.

Covers:
- _fmt: safe placeholder filling, missing fields, scenes padding, key_features join
- build_floor_prompts: DETAIL vs HERO selection, floors_count truncation,
  plan hint injection (style / color / tone), preserve field carryover
- build_image_prompt_en: preserve-level switching, input_type switching,
  retry_feedback injection, unknown-value fallback
"""
from __future__ import annotations

import os
import sys

import pytest

# Ensure backend is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from services_v2 import prompt_builder as pb  # noqa: E402


# ---------- _fmt ----------

def test_fmt_fills_all_placeholders():
    tpl = "{main_color}{subcategory} - {age_range}{gender} - {recommended_scenes[0]}"
    info = {
        "main_color": "粉色",
        "subcategory": "家居服",
        "age_range": "3-6岁",
        "gender": "女童",
        "recommended_scenes": ["居家", "幼儿园", "户外"],
    }
    out = pb._fmt(tpl, info)
    assert out == "粉色家居服 - 3-6岁女童 - 居家"


def test_fmt_missing_scenes_are_padded_to_four():
    tpl = "{recommended_scenes[0]} / {recommended_scenes[1]} / {recommended_scenes[2]} / {recommended_scenes[3]}"
    out = pb._fmt(tpl, {"recommended_scenes": ["居家"]})
    # padded with the last scene → all four slots filled with '居家'
    assert out == "居家 / 居家 / 居家 / 居家"


def test_fmt_empty_scenes_uses_default_trio():
    tpl = "{recommended_scenes[0]}"
    out = pb._fmt(tpl, {})
    assert out in {"幼儿园", "户外游乐", "居家"}


def test_fmt_key_features_joined_top3():
    tpl = "卖点:{key_features}"
    out = pb._fmt(tpl, {"key_features": ["A", "B", "C", "D"]})
    assert out == "卖点:A、B、C"


def test_fmt_key_features_default_when_empty():
    out = pb._fmt("{key_features}", {"key_features": []})
    assert out == "舒适/可爱/实用"


def test_fmt_missing_field_defaults_to_empty_string():
    out = pb._fmt("{main_color}{subcategory}", {})
    assert out == ""


def test_fmt_fallback_returns_template_on_bad_key():
    tpl = "{nonexistent_field_xyz}"
    # Should not raise; falls back to the raw template
    out = pb._fmt(tpl, {"main_color": "x"})
    assert out == tpl


# ---------- build_floor_prompts ----------

BASIC_INFO = {
    "subcategory": "家居服",
    "age_range": "3-6岁",
    "gender": "女童",
    "main_color": "粉色",
    "material_guess": "棉",
    "style": "可爱软萌",
    "key_features": ["假两件", "蕾丝"],
    "recommended_scenes": ["居家", "幼儿园", "户外"],
}
BASIC_PLAN = {
    "style_desc": "奶油粉柔光",
    "color_scheme": "#FFD1DC + #FFF8F0",
    "copywriting_tone": "温柔细腻",
}


def test_build_floor_prompts_detail_default():
    res = pb.build_floor_prompts("detail", BASIC_INFO, BASIC_PLAN, floors_count=4)
    assert len(res) == 4
    assert res[0]["name"] == "首屏钩子"
    assert res[1]["name"] == "面料证据"
    assert res[0]["order"] == 0
    assert res[3]["order"] == 3
    # plan hints injected
    for f in res:
        assert "奶油粉柔光" in f["prompt_cn"]
        assert "#FFD1DC" in f["prompt_cn"]
        assert "温柔细腻" in f["prompt_cn"]
        assert "大留白" in f["prompt_cn"]
        assert "不要拼贴堆叠" in f["prompt_cn"]


def test_build_floor_prompts_hero_switches_template():
    res = pb.build_floor_prompts("hero", BASIC_INFO, BASIC_PLAN, floors_count=3)
    assert len(res) == 3
    assert res[0]["name"].startswith("主图 1")
    assert res[0]["preserve"] == "outfit"
    assert res[2]["preserve"] == "outfit"
    assert "东亚儿童模特" in res[0]["prompt_cn"]
    assert "不要拼图" in res[2]["prompt_cn"]
    assert "不要纯空白" in res[0]["prompt_cn"]
    assert "手机端可读" in res[0]["prompt_cn"] or "手机缩略图可读" in res[0]["prompt_cn"]
    assert "动作与主图一不同" in res[1]["prompt_cn"]
    assert "不要普通模特照" in res[1]["prompt_cn"]
    # HERO first floor uses 1:1 ratio
    assert res[0]["aspect_ratio"] == "1:1"


def test_build_floor_prompts_hero_platform_and_strategy_affect_prompt():
    info = {
        **BASIC_INFO,
        "platform": "抖店",
        "hero_selling_points": "A 类安全、不起球",
        "hero_first_image_style": "强卖点海报",
        "hero_model_requirement": "不要模特",
        "hero_text_level": "强卖点文字",
        "hero_visual_taboo": "不要贴纸",
    }
    res = pb.build_floor_prompts("hero", info, BASIC_PLAN, floors_count=5)
    assert "东亚儿童模特穿着本款" in res[0]["prompt_cn"]
    assert "A 类安全、不起球" in res[0]["prompt_cn"]
    assert "不出现真人模特" in res[1]["prompt_cn"]
    assert "不要海报风" in res[2]["prompt_cn"]
    assert "抖店主图" in res[4]["prompt_cn"]
    assert "视觉禁区:不要贴纸" in res[0]["prompt_cn"]


INFO_FLAT = {"prompt_en": "pink cotton outfit", "age_range": "3-6", "input_type": "flat"}
INFO_MANNEQUIN = {"prompt_en": "x", "age_range": "3-6", "input_type": "mannequin"}
INFO_MODEL = {"prompt_en": "x", "age_range": "3-6", "input_type": "model"}


def test_image_prompt_en_includes_hero_requirements_and_text_ban():
    info = {
        **INFO_FLAT,
        "hero_selling_points": "A 类安全、不起球",
        "hero_first_image_style": "白底商品图",
        "hero_model_requirement": "不要真人脸",
        "hero_text_level": "无文字",
        "hero_visual_taboo": "不要贴纸",
    }
    out = pb.build_image_prompt_en("主图 1 · 首图 layout brief", info, preserve="outfit")
    assert "HERO SELLING POINTS" in out
    assert "A 类安全、不起球" in out
    assert "HERO TEXT BAN" in out
    assert "Do not render any text" in out
    assert "不要贴纸" in out


def test_build_floor_prompts_respects_floors_count():
    res = pb.build_floor_prompts("detail", BASIC_INFO, BASIC_PLAN, floors_count=1)
    assert len(res) == 1
    res8 = pb.build_floor_prompts("detail", BASIC_INFO, BASIC_PLAN, floors_count=99)
    # DETAIL_FLOORS has 8 entries max
    assert len(res8) == 8


def test_build_floor_prompts_preserves_level_flag():
    res = pb.build_floor_prompts("detail", BASIC_INFO, BASIC_PLAN, floors_count=8)
    preserves = [f["preserve"] for f in res]
    # Template order defined in prompt_builder.py:
    # strict / strict / outfit / strict / strict / outfit / loose / loose
    assert preserves == ["strict", "strict", "outfit", "strict", "strict", "outfit", "loose", "loose"]


def test_build_floor_prompts_platform_and_reference_hints_affect_prompt():
    info = {
        **BASIC_INFO,
        "platform": "小红书",
        "language": "英文",
        "reference_analysis": {
            "composition": "单模特居中",
            "color_tone": "奶油粉",
            "typography": "圆润标题字",
        },
    }
    res = pb.build_floor_prompts("detail", info, BASIC_PLAN, floors_count=1)
    assert "适配平台:小红书" in res[0]["prompt_cn"]
    assert "输出语言:英文" in res[0]["prompt_cn"]
    assert "use short English only" in res[0]["prompt_cn"]
    assert "参考图风格" in res[0]["prompt_cn"]
    assert "单模特居中" in res[0]["prompt_cn"]


def test_build_floor_prompts_detail_uses_conversion_and_plan_logic():
    info = {
        **BASIC_INFO,
        "material_guess": "棉氨混纺",
        "user_product_info": "尺码90-140,夏季出门游玩",
        "recommended_scenes": ["出门游玩", "游乐场", "日常通勤"],
    }
    plan = {
        **BASIC_PLAN,
        "floor_logic": "1.首屏-夏季清爽利益点 → 2.面料-棉氨混纺弹力证据 → 3.尺码-90-140购买决策",
    }
    res = pb.build_floor_prompts("detail", info, plan, floors_count=4)
    joined = "\n".join(f["prompt_cn"] for f in res)
    assert "详情页成交结构优先" in joined
    assert "材质/尺码/场景/工艺/保障各司其职" in joined
    assert "所选方案楼层逻辑" in joined
    assert "棉氨混纺" in joined
    assert "90/100/110/120/130/140" in joined
    assert "出门游玩" in joined


def test_detail_plan_prompts_require_conversion_material_size_scene_rules():
    for prompt in (pb.PLAN_3_STYLES_PROMPT, pb.FLOOR_PLAN_PROMPT, pb.PLAN_REFERENCE_PROMPT):
        assert "成交链路" in prompt or "购买决策链" in prompt
        assert "材质" in prompt
        assert "尺码" in prompt
        assert "使用场景" in prompt
        assert "不得编造" in prompt or "不要编造" in prompt
        assert "检测数据" in prompt
        assert "销量" in prompt
        assert "晒单" in prompt
        assert "售后权益" in prompt


def test_hero_plan_prompt_requires_main_image_strategy_not_detail_floors():
    prompt = pb.PLAN_HERO_STYLES_PROMPT
    assert "主图/辅图视觉方案" in prompt
    assert "首图完整展示 → 穿着效果 → 核心卖点 → 细节质感 → 氛围信任" in prompt
    assert "不是详情页楼层策略" in prompt
    assert "图上文字最多 1-2 个短卖点" in prompt
    assert "第4张细节质感必须写入该材质原文" in prompt
    assert "使用场景原文" in prompt
    assert "检测数据" in prompt
    assert "销量" in prompt
    assert "售后权益" in prompt


def test_detail_floor_templates_do_not_invent_trust_claims():
    joined = "\n".join(f["prompt_cn"] for f in pb.DETAIL_FLOORS)
    assert "不得编造认证/检测/销量/晒单/材质" in joined
    assert "不得编造七天无理由/包邮/品质承诺/官方认证" in joined
    assert "七天无理由/包邮/品质承诺" not in pb.DETAIL_FLOORS[-1]["prompt_cn"].split("不得编造", 1)[0]


def test_build_floor_prompts_hero_template_drives_first_prompt():
    info = {
        **BASIC_INFO,
        "reference_analysis": {
            "composition": "左大右小三分屏",
            "background_type": "暖白棚拍背景",
            "color_tone": "奶油粉",
            "hero_template": {
                "template_type": "三拼卖点贴片型",
                "subject_arrangement": "左侧大主体,右侧两个细节小窗",
                "product_presentation": "平铺+细节组合",
                "selling_point_slots": ["右上角圆角标签", "底部短标题"],
                "text_slot_level": "少字",
                "text_slot_positions": ["右上角", "底部"],
                "background_constraints": "暖白背景,少道具",
                "visual_taboo_guess": ["不要改成满屏拼贴"],
            },
        },
    }
    res = pb.build_floor_prompts("hero", info, BASIC_PLAN, floors_count=3)
    assert "参考图结构延续首图" in res[0]["prompt_cn"]
    assert "三拼卖点贴片型" in res[0]["prompt_cn"]
    assert "左侧大主体" in res[0]["prompt_cn"]
    assert "柔和层次" in res[0]["prompt_cn"]
    assert "手机缩略图可读" in res[0]["prompt_cn"] or "手机端可读" in res[0]["prompt_cn"]
    assert "参考模板布局骨架" in res[1]["prompt_cn"]
    assert "卖点槽位" in res[1]["prompt_cn"]
    assert "不要普通模特照" in res[1]["prompt_cn"]
    assert "参考图卖点槽位" in res[2]["prompt_cn"]
    assert "不要普通模特照" not in res[2]["prompt_cn"]
    assert res[0]["risk_score"] >= 35
    assert res[0]["prompt_mode"] in {"compressed", "textless_safe", "ultra_safe"}


def test_score_floor_generation_risk_marks_marketing_hero_as_high():
    info = {
        **BASIC_INFO,
        "reference_analysis": {"hero_template": {"template_type": "三拼"}},
        "age_range": "3-6岁",
        "hero_selling_points": "A类品质 母婴材质 上新热推",
        "user_extra": "需要海报感和中文卖点标签",
    }
    risk = pb.score_floor_generation_risk("hero", "主图 3 · 核心卖点", "海报卖点 文案 标签", info, preserve="strict")
    assert risk["risk_score"] >= 60
    assert risk["prompt_mode"] in {"textless_safe", "ultra_safe"}
    assert risk["risk_reasons"]





def test_image_prompt_en_hero_layout_softens_text_rules():
    info = {
        **INFO_FLAT,
        "hero_selling_points": "舒适亲肤、柔软透气",
        "hero_first_image_style": "强卖点海报",
        "hero_text_level": "强卖点文字",
    }
    out = pb.build_image_prompt_en("主图 3 · 核心卖点 layout brief", info, preserve="outfit")
    assert "HERO TEXT GUARD" in out
    assert "secondary to the child model" in out
    assert "Any on-image text must stay minimal" in out
    assert "MUST correspond to the listed FACTS" not in out


def test_image_prompt_en_hero_one_two_allow_readable_labels():
    info = {
        **INFO_FLAT,
        "hero_selling_points": "舒适亲肤、柔软透气",
        "hero_text_level": "强卖点文字",
        "reference_analysis": {
            "hero_template": {
                "template_type": "卖点卡片型",
                "text_slot_positions": ["右上角"],
            },
        },
    }
    out1 = pb.build_image_prompt_en("主图 1 · 首图 layout brief", info, preserve="outfit")
    out2 = pb.build_image_prompt_en("主图 2 · 穿着效果 layout brief", info, preserve="outfit")
    assert "medium-sized" in out1
    assert "readable on mobile" in out1
    assert "medium-sized" in out2
    assert "readable on mobile" in out2
    assert "tiny Chinese selling-point line" not in out1
    assert "tiny Chinese selling-point line" not in out2


def test_image_prompt_en_safety_softened_mode_adds_minimal_text_rule():
    info = {
        **INFO_FLAT,
        "hero_selling_points": "舒适亲肤、柔软透气",
    }
    out = pb.build_image_prompt_en("主图 1 · 首图 layout brief", info, preserve="outfit", risk_mode="safety_softened")
    assert "Any on-image text must stay minimal" in out
    assert "MUST correspond to the listed FACTS" not in out


INFO_MANNEQUIN = {"prompt_en": "x", "age_range": "3-6", "input_type": "mannequin"}
INFO_MODEL = {"prompt_en": "x", "age_range": "3-6", "input_type": "model"}


def test_image_prompt_en_preserve_strict_locks_garment():
    out = pb.build_image_prompt_en("layout brief", INFO_FLAT, preserve="strict")
    assert "IDENTICAL to the reference" in out
    assert "ONLY change background" in out


def test_image_prompt_en_preserve_outfit_allows_pose():
    out = pb.build_image_prompt_en("layout brief", INFO_FLAT, preserve="outfit")
    assert "change the model's pose" in out
    assert "clothing itself is locked" in out


def test_image_prompt_en_preserve_loose_allows_creative():
    out = pb.build_image_prompt_en("layout brief", INFO_FLAT, preserve="loose")
    assert "creative freedom" in out


def test_image_prompt_en_preserve_unknown_falls_back_to_outfit():
    out_known = pb.build_image_prompt_en("x", INFO_FLAT, preserve="outfit")
    out_unknown = pb.build_image_prompt_en("x", INFO_FLAT, preserve="nonsense")
    # Same preserve clause → substrings match
    assert "clothing itself is locked" in out_unknown
    assert out_known.split(" IMPORTANT")[0] == out_unknown.split(" IMPORTANT")[0]


def test_image_prompt_en_input_type_flat_mentions_flat_lay():
    out = pb.build_image_prompt_en("x", INFO_FLAT, preserve="outfit")
    assert "FLAT-LAY" in out


def test_image_prompt_en_input_type_mannequin_preserves_silhouette():
    out = pb.build_image_prompt_en("x", INFO_MANNEQUIN, preserve="outfit")
    assert "MANNEQUIN" in out
    # mannequin hint must call out silhouette + sleeve + hem explicitly
    assert "silhouette" in out
    assert "sleeve" in out.lower() or "hem" in out.lower()


def test_image_prompt_en_input_type_model_preserves_garment_100pct():
    out = pb.build_image_prompt_en("x", INFO_MODEL, preserve="outfit")
    assert "REAL model" in out
    # The point of "model" hint: swap face/body/pose, keep clothes exactly
    assert "preserve the garment 100%" in out
    assert "Replace ONLY the model" in out
    assert "child-safe" in out
    assert "non-sexualized" in out


def test_image_prompt_en_input_type_unknown_falls_back_to_flat():
    info = {**INFO_FLAT, "input_type": "mystery"}
    out = pb.build_image_prompt_en("x", info, preserve="outfit")
    assert "FLAT-LAY" in out


def test_image_prompt_en_retry_feedback_injected():
    out = pb.build_image_prompt_en(
        "x", INFO_FLAT, preserve="outfit",
        retry_feedback="previous image had wrong button color",
    )
    assert "IMPORTANT FIX FROM PREVIOUS ATTEMPT" in out
    assert "wrong button color" in out


def test_image_prompt_en_no_retry_feedback_by_default():
    out = pb.build_image_prompt_en("x", INFO_FLAT, preserve="outfit")
    assert "IMPORTANT FIX FROM PREVIOUS ATTEMPT" not in out


def test_image_prompt_en_includes_visual_clarity_instruction():
    out = pb.build_image_prompt_en("layout brief", INFO_FLAT, preserve="strict")
    assert "VISUAL CLARITY" in out
    assert "uncluttered" in out
    assert "Avoid collage layouts" in out


def test_image_prompt_en_includes_platform_and_reference_facts():
    info = {
        **INFO_FLAT,
        "platform": "抖店",
        "language": "英文",
        "reference_analysis": {
            "layout": "上文案下产品",
            "color_tone": "暖白柔光",
            "core_technique": "大留白",
        },
    }
    out = pb.build_image_prompt_en("layout brief", info, preserve="strict")
    assert "TARGET PLATFORM: 抖店" in out
    assert "OUTPUT LANGUAGE: English" in out
    assert "English only" in out
    assert "STYLE REFERENCE" in out
    assert "上文案下产品" in out


def test_image_prompt_en_material_size_and_scene_are_hard_constraints():
    info = {
        **INFO_FLAT,
        "material_guess": "棉氨混纺",
        "key_features": ["弹力舒适", "亲肤透气"],
        "user_product_info": "尺码90-140",
        "recommended_scenes": ["出门游玩", "游乐场"],
    }
    out = pb.build_image_prompt_en("尺码决策 layout brief", info, preserve="strict")
    assert "MATERIAL" in out
    assert "棉氨混纺" in out
    assert "based only on this exact material" in out
    assert "do not imply any other fiber" in out
    assert "90/100/110/120/130/140" in out
    assert "USER SCENES" in out
    assert "出门游玩" in out


def test_image_prompt_en_includes_child_safety_style_for_template_lock():
    info = {
        **INFO_FLAT,
        "reference_analysis": {
            "composition": "单模特居中留白",
            "background_type": "纯白棚拍",
            "hero_template": {
                "template_type": "单模特白底",
                "subject_arrangement": "模特居中,顶部留白",
                "product_presentation": "上身展示",
                "selling_point_slots": ["左上角短标签"],
                "text_slot_level": "少字",
                "text_slot_positions": ["左上角"],
                "background_constraints": "纯白背景",
            },
        },
    }
    out = pb.build_image_prompt_en("主图 1 · 首图 layout brief", info, preserve="outfit")
    assert "CHILD SAFETY STYLE" in out
    assert "non-adultized" in out


def test_image_prompt_en_uses_default_when_prompt_en_missing():
    info = {"age_range": "3-6", "input_type": "flat"}
    out = pb.build_image_prompt_en("x", info, preserve="outfit")
    assert "cute east-asian child kidswear" in out


def test_image_prompt_en_includes_floor_brief_and_age():
    out = pb.build_image_prompt_en("FLOOR_BRIEF_XYZ", INFO_FLAT, preserve="outfit")
    assert "FLOOR_BRIEF_XYZ" in out
    assert "3-6" in out


# ---------- 平铺/挂拍 flatlay mode ----------

FLATLAY_INFO = {"subcategory": "连衣裙", "main_color": "粉色", "material_guess": "纯棉", "prompt_en": "x", "age_range": "3-6", "input_type": "flat"}


def test_build_floor_prompts_flatlay_only_returns_no_model_floors():
    floors = pb.build_floor_prompts("hero", {**FLATLAY_INFO, "hero_flatlay_mode": "only"}, {}, floors_count=5)
    assert len(floors) == 5
    for f in floors:
        assert f["preserve"] == "strict"
        assert "平铺" in f["name"] or "挂拍" in f["name"]
        assert f["prompt_mode"] == "normal"
        assert f["risk_score"] == 0


def test_build_floor_prompts_flatlay_only_subcategory_in_prompt():
    floors = pb.build_floor_prompts("hero", {**FLATLAY_INFO, "hero_flatlay_mode": "only", "subcategory": "短袖T恤"}, {}, floors_count=3)
    for f in floors:
        assert "短袖T恤" in f["prompt_cn"]


def test_build_floor_prompts_flatlay_only_floors_count_respected():
    floors3 = pb.build_floor_prompts("hero", {**FLATLAY_INFO, "hero_flatlay_mode": "only"}, {}, floors_count=3)
    assert len(floors3) == 3


def test_build_floor_prompts_no_flatlay_mode_unchanged():
    floors = pb.build_floor_prompts("hero", {**FLATLAY_INFO}, {}, floors_count=5)
    names = [f["name"] for f in floors]
    assert any("主图" in n for n in names)


def test_image_prompt_en_flatlay_floor_no_human():
    info = {**FLATLAY_INFO}
    out = pb.build_image_prompt_en("layout brief", info, preserve="strict", floor_name="平铺主图")
    assert "NO HUMAN FIGURES" in out
    assert "flat-lay" in out.lower()
    assert "no person" in out


def test_image_prompt_en_hanger_floor_no_human():
    info = {**FLATLAY_INFO}
    out = pb.build_image_prompt_en("layout brief", info, preserve="strict", floor_name="挂拍正面")
    assert "NO HUMAN FIGURES" in out
    assert "Hanger shot" in out
    assert "no person" in out


def test_image_prompt_en_flatlay_no_text_rendered():
    info = {**FLATLAY_INFO}
    out = pb.build_image_prompt_en("layout brief", info, preserve="strict", floor_name="平铺细节")
    assert "Do NOT render any readable text" in out


def test_image_prompt_en_normal_floor_not_affected_by_floor_name_param():
    info = {**INFO_FLAT}
    out = pb.build_image_prompt_en("FLOOR_BRIEF_XYZ", info, preserve="outfit", floor_name="主图 1 · 首图")
    assert "NO HUMAN FIGURES" not in out
    assert "FLOOR_BRIEF_XYZ" in out


# ---------- 平铺主图 Prompt 质量强化 ----------

def test_image_prompt_en_flatlay_main_has_frame_fill_hint():
    """平铺主图英文 prompt 必须包含商品占画面比例指引（防止 AI 生成过小商品）。"""
    out = pb.build_image_prompt_en("layout brief", {**FLATLAY_INFO}, preserve="strict", floor_name="平铺主图")
    assert "65%" in out or "fills approximately" in out


def test_image_prompt_en_flatlay_main_has_sleeve_symmetry():
    """平铺主图英文 prompt 必须包含袖子对称指引。"""
    out = pb.build_image_prompt_en("layout brief", {**FLATLAY_INFO}, preserve="strict", floor_name="平铺主图")
    assert "symmetr" in out.lower()


def test_image_prompt_en_flatlay_main_has_collar_instruction():
    """平铺主图英文 prompt 必须包含领口/领部平展指引。"""
    out = pb.build_image_prompt_en("layout brief", {**FLATLAY_INFO}, preserve="strict", floor_name="平铺主图")
    assert "collar" in out.lower() and "flat" in out.lower()


def test_image_prompt_en_flatlay_has_arrangement_section():
    """平铺楼层英文 prompt 必须包含 ARRANGEMENT 区块。"""
    out = pb.build_image_prompt_en("layout brief", {**FLATLAY_INFO}, preserve="strict", floor_name="平铺主图")
    assert "ARRANGEMENT" in out


def test_image_prompt_en_flatlay_set_has_outfit_arrangement():
    """套装平铺 prompt 必须包含上下装分别排布的指引。"""
    info = {**FLATLAY_INFO, "subcategory": "短袖套装"}
    out = pb.build_image_prompt_en("layout brief", info, preserve="strict", floor_name="平铺主图")
    assert "ARRANGEMENT" in out
    assert "top" in out.lower() and "bottom" in out.lower()


def test_image_prompt_en_flatlay_top_has_sleeve_collar_instruction():
    """T恤/上衣平铺 prompt 必须包含领口平展和袖子对称指引。"""
    info = {**FLATLAY_INFO, "subcategory": "短袖T恤"}
    out = pb.build_image_prompt_en("layout brief", info, preserve="strict", floor_name="平铺主图")
    assert "sleeves" in out.lower() or "sleeve" in out.lower()
    assert "collar" in out.lower()


def test_image_prompt_en_flatlay_pants_has_legs_instruction():
    """裤子平铺 prompt 必须包含裤腿平行对称指引。"""
    info = {**FLATLAY_INFO, "subcategory": "长裤"}
    out = pb.build_image_prompt_en("layout brief", info, preserve="strict", floor_name="平铺主图")
    assert "leg" in out.lower() or "legs" in out.lower()


def test_build_floor_prompts_flatlay_cn_has_frame_fill():
    """平铺主图中文楼层模板必须包含商品占画面比例约束。"""
    floors = pb.build_floor_prompts("hero", {**FLATLAY_INFO, "hero_flatlay_mode": "only"}, {}, floors_count=1)
    assert "65%" in floors[0]["prompt_cn"] or "占画面" in floors[0]["prompt_cn"]


def test_build_floor_prompts_flatlay_cn_no_wrinkle():
    """平铺主图中文楼层模板必须包含无褶皱约束。"""
    floors = pb.build_floor_prompts("hero", {**FLATLAY_INFO, "hero_flatlay_mode": "only"}, {}, floors_count=1)
    assert "褶皱" in floors[0]["prompt_cn"] or "堆叠" in floors[0]["prompt_cn"]


def test_image_prompt_en_flatlay_main_has_dark_surface():
    """平铺主图英文 prompt 必须指定深色亚光木桌面。"""
    out = pb.build_image_prompt_en("layout brief", {**FLATLAY_INFO}, preserve="strict", floor_name="平铺主图")
    assert "dark charcoal" in out.lower() or "charcoal" in out.lower()


def test_image_prompt_en_flatlay_main_has_camera_angle():
    """平铺主图英文 prompt 必须包含 50-60° 斜侧俯拍指引。"""
    out = pb.build_image_prompt_en("layout brief", {**FLATLAY_INFO}, preserve="strict", floor_name="平铺主图")
    assert "50-60" in out or "overhead" in out.lower()


def test_image_prompt_en_flatlay_multi_sku_shows_all_variants():
    """多 SKU 平铺主图 prompt 必须包含色版数量及扇形排布指引。"""
    info = {**FLATLAY_INFO, "sku_count": 3}
    out = pb.build_image_prompt_en("layout brief", info, preserve="strict", floor_name="平铺主图")
    assert "3" in out and ("color variant" in out.lower() or "colorway" in out.lower())


def test_image_prompt_en_flatlay_single_sku_no_multi_variant_text():
    """单 SKU 平铺主图 prompt 不应出现多色版描述。"""
    info = {**FLATLAY_INFO, "sku_count": 1}
    out = pb.build_image_prompt_en("layout brief", info, preserve="strict", floor_name="平铺主图")
    assert "color variant" not in out.lower()


def test_image_prompt_en_flatlay_no_shoes_in_props():
    """平铺主图 prompt 道具候选列表不应出现鞋履（CONSTRAINTS 中的负向约束除外）。"""
    out = pb.build_image_prompt_en("layout brief", {**FLATLAY_INFO}, preserve="strict", floor_name="平铺主图")
    # "shoe" may appear in CONSTRAINTS as a negative guard — only check the props list section
    props_section = out.lower().split("constraints")[0] if "constraints" in out.lower() else out.lower()
    assert "sandal" not in props_section
    assert "sneaker" not in props_section
