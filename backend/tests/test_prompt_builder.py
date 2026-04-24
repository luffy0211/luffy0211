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
    assert res[1]["name"] == "面料卖点"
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
    assert "强卖点海报" in res[0]["prompt_cn"]
    assert "A 类安全、不起球" in res[0]["prompt_cn"]
    assert "不出现真人模特" in res[1]["prompt_cn"]
    assert "抖店主图" in res[4]["prompt_cn"]
    assert "视觉禁区:不要贴纸" in res[0]["prompt_cn"]


def test_image_prompt_en_includes_hero_requirements_and_text_ban():
    info = {
        **INFO_FLAT,
        "hero_selling_points": "A 类安全、不起球",
        "hero_first_image_style": "白底商品图",
        "hero_model_requirement": "不要真人脸",
        "hero_text_level": "无文字",
        "hero_visual_taboo": "不要贴纸",
    }
    out = pb.build_image_prompt_en("layout brief", info, preserve="strict")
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
    res = pb.build_floor_prompts("hero", info, BASIC_PLAN, floors_count=1)
    assert "参考图模板高还原首图" in res[0]["prompt_cn"]
    assert "三拼卖点贴片型" in res[0]["prompt_cn"]
    assert "左侧大主体" in res[0]["prompt_cn"]
    assert "右上角圆角标签" in res[0]["prompt_cn"]


def test_image_prompt_en_includes_template_lock():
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
    out = pb.build_image_prompt_en("layout brief", info, preserve="strict")
    assert "TEMPLATE LOCK" in out
    assert "单模特白底" in out
    assert "模特居中" in out
    assert "PRODUCT LOCK" in out
    assert "ALLOWED FLEX" in out


# ---------- build_image_prompt_en ----------

INFO_FLAT = {"prompt_en": "pink cotton outfit", "age_range": "3-6", "input_type": "flat"}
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


def test_image_prompt_en_uses_default_when_prompt_en_missing():
    info = {"age_range": "3-6", "input_type": "flat"}
    out = pb.build_image_prompt_en("x", info, preserve="outfit")
    assert "cute east-asian child kidswear" in out


def test_image_prompt_en_includes_floor_brief_and_age():
    out = pb.build_image_prompt_en("FLOOR_BRIEF_XYZ", INFO_FLAT, preserve="outfit")
    assert "FLOOR_BRIEF_XYZ" in out
    assert "3-6" in out
