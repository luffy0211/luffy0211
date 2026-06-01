import importlib
import sys
import types

import pytest


@pytest.mark.asyncio
async def test_rpc_content_monitor_merges_xhs_sources(monkeypatch):
    mod = importlib.import_module("jvlang.agent_rpc.rpc_content_monitor")

    ark_module = types.ModuleType("agent_scripts.xhs_note_monitor")
    creator_module = types.ModuleType("crawler.scrape_xhs_creator_notes")

    async def fake_ark(account_name, limit, max_scrolls, timeout, keep_open):
        return {
            "ok": True,
            "notes": [
                {
                    "title": "Test note",
                    "published_at_text": "发布时间：2026-06-01 12:00",
                    "views": 4,
                    "status": "published",
                    "pay_order_count": 2,
                }
            ],
        }

    async def fake_creator(profile_name, headless, scrolls, profile_mode):
        return {
            "ok": True,
            "notes": [
                {
                    "title": " Test note ",
                    "published_at": "2026-06-01 12:00",
                    "views": 10,
                    "likes": 1,
                    "comments": 2,
                    "collects": 3,
                    "shares": 4,
                }
            ],
        }

    ark_module.scrape_notes = fake_ark
    creator_module.scrape_notes = fake_creator
    monkeypatch.setitem(sys.modules, "agent_scripts.xhs_note_monitor", ark_module)
    monkeypatch.setitem(sys.modules, "crawler.scrape_xhs_creator_notes", creator_module)

    result = await mod.rpc_content_monitor({"platform": "xhs", "source": "all", "account_name": "shop"})

    assert result["ok"] is True
    assert result["count"] == 1
    assert result["contents"][0]["views"] == 10
    assert result["contents"][0]["ark_views"] == 4
    assert result["contents"][0]["creator_views"] == 10
    assert result["contents"][0]["likes"] == 1
    assert result["contents"][0]["pay_order_count"] == 2


@pytest.mark.asyncio
async def test_rpc_content_monitor_rejects_unsupported_platform():
    mod = importlib.import_module("jvlang.agent_rpc.rpc_content_monitor")

    result = await mod.rpc_content_monitor({"platform": "doudian"})

    assert result["ok"] is False
    assert result["unsupported"] is True
