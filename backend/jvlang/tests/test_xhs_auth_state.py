import json
import sys
import types
from pathlib import Path

import pytest

from jvlang.agent_rpc.rpc_login import rpc_login
from jvlang.agent_rpc.rpc_upload_batch import rpc_upload_batch
from jvlang.agent_rpc.xhs_auth_state import XHS_STATE_UNUSABLE_ERROR, has_xhs_auth_state


def _write_state(path: Path, *, cookies=None, origins=None) -> None:
    path.write_text(
        json.dumps({"cookies": cookies or [], "origins": origins or []}),
        encoding="utf-8",
    )


def test_xhs_auth_state_rejects_anti_bot_only_state(tmp_path):
    state_file = tmp_path / "xhs_czy_state.json"
    _write_state(
        state_file,
        cookies=[
            {
                "name": "acw_tc",
                "value": "0" * 62,
                "domain": "ark.xiaohongshu.com",
                "expires": 9999999999,
            }
        ],
        origins=[
            {
                "origin": "https://ark.xiaohongshu.com",
                "localStorage": [{"name": "ark-root-layout-cache", "value": "v3"}],
            }
        ],
    )

    assert has_xhs_auth_state(str(state_file), now=1000) is False


def test_xhs_auth_state_accepts_merchant_storage_token(tmp_path):
    state_file = tmp_path / "xhs_czy_state.json"
    _write_state(
        state_file,
        origins=[
            {
                "origin": "https://ark.xiaohongshu.com",
                "localStorage": [{"name": "merchant-auth-token", "value": "t" * 64}],
            }
        ],
    )

    assert has_xhs_auth_state(str(state_file), now=1000) is True


def test_xhs_auth_state_rejects_expired_auth_cookie(tmp_path):
    state_file = tmp_path / "xhs_czy_state.json"
    _write_state(
        state_file,
        cookies=[
            {
                "name": "seller_session",
                "value": "s" * 64,
                "domain": ".xiaohongshu.com",
                "expires": 999,
            }
        ],
    )

    assert has_xhs_auth_state(str(state_file), now=1000) is False


@pytest.mark.asyncio
async def test_rpc_login_rejects_xhs_state_without_auth(tmp_path, monkeypatch):
    state_file = tmp_path / "xhs_czy_state.json"

    config = types.ModuleType("config")

    def get_state_file(platform_code, account_name=None):
        return str(state_file)

    config.get_state_file = get_state_file
    monkeypatch.setitem(sys.modules, "config", config)

    login_pkg = types.ModuleType("login")
    login_module = types.ModuleType("login.xiaohongshu_login")

    async def login_and_save_state(account_name=None):
        _write_state(
            state_file,
            cookies=[
                {
                    "name": "acw_tc",
                    "value": "0" * 62,
                    "domain": "ark.xiaohongshu.com",
                    "expires": 9999999999,
                }
            ],
        )
        return {"state_file": str(state_file)}

    login_module.login_and_save_state = login_and_save_state
    monkeypatch.setitem(sys.modules, "login", login_pkg)
    monkeypatch.setitem(sys.modules, "login.xiaohongshu_login", login_module)

    result = await rpc_login({"platform": "xhs", "account_name": "czy", "capability": "listing"})

    assert result["ok"] is False
    assert result["error"] == XHS_STATE_UNUSABLE_ERROR


@pytest.mark.asyncio
async def test_rpc_upload_batch_rejects_unusable_xhs_state_before_browser(tmp_path, monkeypatch):
    state_file = tmp_path / "xhs_czy_state.json"
    _write_state(
        state_file,
        cookies=[
            {
                "name": "acw_tc",
                "value": "0" * 62,
                "domain": "ark.xiaohongshu.com",
                "expires": 9999999999,
            }
        ],
    )

    config = types.ModuleType("config")
    config.BROWSER_CHANNEL = "msedge"
    config.WEIXIN_STATE_FILE = str(tmp_path / "weixin_state.json")
    config.SHIPINHAO_STATE_FILE = str(tmp_path / "shipinhao_state.json")
    config.XHS_STATE_FILE = str(state_file)
    config.DOUDIAN_STATE_FILE = str(tmp_path / "doudian_state.json")
    config.QIANNIU_STATE_FILE = str(tmp_path / "qianniu_state.json")
    config.PINDUODUO_STATE_FILE = str(tmp_path / "pinduoduo_state.json")
    config.WEIXIN_GOODS_URL = "https://example.com/weixin"
    config.WEIXIN_MICRO_APP = ""
    config.SHIPINHAO_GOODS_URL = "https://example.com/shipinhao"
    config.SHIPINHAO_MICRO_APP = ""
    config.XHS_GOODS_URL = "https://ark.xiaohongshu.com/app-item/create"
    config.DOUDIAN_GOODS_URL = "https://example.com/doudian"
    config.QIANNIU_GOODS_URL = "https://example.com/qianniu"
    config.PINDUODUO_GOODS_URL = "https://example.com/pinduoduo"

    def get_state_file(platform_code, account_name=None):
        return str(state_file)

    config.get_state_file = get_state_file
    monkeypatch.setitem(sys.modules, "config", config)

    utils_pkg = types.ModuleType("utils")
    browser_module = types.ModuleType("utils.browser")
    browser_module.launch_browser = None
    browser_module.create_context = None

    async def handle_popups(page):
        return None

    browser_module.handle_popups = handle_popups
    monkeypatch.setitem(sys.modules, "utils", utils_pkg)
    monkeypatch.setitem(sys.modules, "utils.browser", browser_module)

    result = await rpc_upload_batch({
        "platform": "xhs",
        "account_name": "czy",
        "browser_mode": "foreground",
        "items": [{"title": "XHS test"}],
    })

    assert result == {"results": [{"ok": False, "error": XHS_STATE_UNUSABLE_ERROR}]}
