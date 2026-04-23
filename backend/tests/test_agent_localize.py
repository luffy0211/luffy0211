"""Unit tests for services_v2/agent_orchestrator._localize.

Pure string-replacement logic — no DB, no network, safe to test in isolation.
"""
from __future__ import annotations

import os
import sys

# Ensure backend is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# agent_orchestrator imports heavy modules (qwen_chat, etc.); we only need _localize
# so pull it via direct module reference.
from services_v2.agent_orchestrator import _localize, _TASK_GOAL_MAP, _CHECKLIST_MAP  # noqa: E402


def test_localize_detail_is_noop():
    src = "你是童装电商详情页策划。每个楼层输出一段。"
    assert _localize(src, "detail") == src


def test_localize_empty_task_type_is_noop():
    src = "详情页 楼层"
    assert _localize(src, "") == src


def test_localize_hero_replaces_detail_keyword():
    src = "你是童装电商详情页策划。"
    out = _localize(src, "hero")
    assert "详情页" not in out
    assert "主图" in out


def test_localize_hero_replaces_lou_ceng():
    src = "楼层规划说明:每个楼层输出一段。"
    out = _localize(src, "hero")
    assert "楼层" not in out
    # Long-form "楼层规划说明" must match first before single "楼层"
    assert "主图规划说明" in out
    # remaining occurrence "每个楼层" → "每个主图"
    assert "每个主图" in out


def test_localize_replica_swaps_both_terms():
    src = "详情页策略 + 每个楼层规划"
    out = _localize(src, "replica")
    assert "详情页" not in out
    assert "楼层" not in out
    assert "复刻" in out
    assert "复刻帧" in out


def test_localize_unknown_type_is_noop():
    src = "详情页 楼层"
    assert _localize(src, "mystery_type") == src


def test_task_goal_map_has_all_three_types():
    assert set(_TASK_GOAL_MAP.keys()) == {"hero", "detail", "replica"}
    assert _TASK_GOAL_MAP["hero"] == "主图视觉"


def test_checklist_map_has_distinct_content_per_type():
    hero = _CHECKLIST_MAP["hero"]
    detail = _CHECKLIST_MAP["detail"]
    replica = _CHECKLIST_MAP["replica"]
    assert hero != detail
    assert hero != replica
    assert detail != replica
    # Hero must NOT ask about sizing / craftsmanship in the first message
    assert "尺码规格" not in hero
    assert "工艺细节" not in hero
    # Detail SHOULD ask about sizing
    assert "尺码规格" in detail
    # Replica must ask about unchangeable elements
    assert "不可变元素" in replica
