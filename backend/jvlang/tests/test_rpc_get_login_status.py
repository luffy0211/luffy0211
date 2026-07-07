import importlib
import json
import sys
import types
from pathlib import Path

import pytest


def _write_valid_xhs_state(path: Path) -> None:
    path.write_text(
        json.dumps({
            "cookies": [],
            "origins": [
                {
                    "origin": "https://ark.xiaohongshu.com",
                    "localStorage": [{"name": "merchant-auth-token", "value": "t" * 64}],
                }
            ],
        }),
        encoding="utf-8",
    )


@pytest.mark.asyncio
async def test_xhs_note_state_is_not_discovered_as_xhs(tmp_path, monkeypatch):
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    (state_dir / "xhs_note_state.json").write_text("{}", encoding="utf-8")
    (state_dir / "xhs_note_xhsn_state.json").write_text("{}", encoding="utf-8")
    _write_valid_xhs_state(state_dir / "xhs_shop_state.json")

    config = types.ModuleType("config")
    config.STATE_DIR = str(state_dir)
    config.TAOBAO_STATE_FILE = str(state_dir / "taobao_state.json")
    config.WEIXIN_STATE_FILE = str(state_dir / "weixin_state.json")
    config.SHIPINHAO_STATE_FILE = str(state_dir / "shipinhao_state.json")
    config.XHS_STATE_FILE = str(state_dir / "xiaohongshu_state.json")
    config.XHS_NOTE_STATE_FILE = str(state_dir / "xhs_note_state.json")
    config.DOUDIAN_STATE_FILE = str(state_dir / "doudian_state.json")
    config.QIANNIU_STATE_FILE = str(state_dir / "qianniu_state.json")
    config.E3E3_STATE_FILE = str(state_dir / "3e3e_state.json")
    config.PINDUODUO_STATE_FILE = str(state_dir / "pinduoduo_state.json")

    def get_state_file(platform_code, account_name=None):
        if account_name:
            return str(state_dir / f"{platform_code}_{account_name}_state.json")
        defaults = {
            "xhs": config.XHS_STATE_FILE,
            "xhs_note": config.XHS_NOTE_STATE_FILE,
        }
        return defaults.get(platform_code, str(state_dir / f"{platform_code}_state.json"))

    config.get_state_file = get_state_file
    config.BROWSER_CHANNEL = "msedge"
    monkeypatch.setitem(sys.modules, "config", config)

    mod = importlib.import_module("jvlang.agent_rpc.rpc_get_login_status")
    result = await mod.rpc_get_login_status({"platforms": ["xhs", "xhs_note"]})

    assert result["xhs"] is True
    assert result["xhs_note"] is True
    assert result["_discovered"]["xhs"] == ["shop"]
    assert result["_discovered"]["xhs_note"] == ["xhsn"]


@pytest.mark.asyncio
async def test_xhs_monitor_auto_login_creates_missing_state(tmp_path, monkeypatch):
    state_dir = tmp_path / "state"
    state_dir.mkdir()

    config = types.ModuleType("config")
    config.XHS_STATE_FILE = str(state_dir / "xiaohongshu_state.json")

    def get_state_file(platform_code, account_name=None):
        return str(state_dir / f"{platform_code}_{account_name}_state.json")

    config.get_state_file = get_state_file
    monkeypatch.setitem(sys.modules, "config", config)

    login_module = types.ModuleType("login.xiaohongshu_login")

    async def login_and_save_state(account_name=None):
        Path(get_state_file("xhs", account_name)).write_text("{}", encoding="utf-8")

    login_module.login_and_save_state = login_and_save_state
    login_pkg = types.ModuleType("login")
    monkeypatch.setitem(sys.modules, "login", login_pkg)
    monkeypatch.setitem(sys.modules, "login.xiaohongshu_login", login_module)

    mod = importlib.import_module("jvlang.agent_rpc.rpc_xhs_monitor")
    ready, error = await mod._ensure_state_file(
        get_state_file("xhs", "xhsn"),
        "xhsn",
        {"browser_mode": "foreground", "auto_login": True},
    )

    assert ready is True
    assert error is None
    assert Path(get_state_file("xhs", "xhsn")).exists()


@pytest.mark.asyncio
async def test_xhs_monitor_hidden_mode_does_not_auto_login(tmp_path, monkeypatch):
    state_dir = tmp_path / "state"
    state_dir.mkdir()

    config = types.ModuleType("config")
    config.XHS_STATE_FILE = str(state_dir / "xiaohongshu_state.json")
    monkeypatch.setitem(sys.modules, "config", config)

    mod = importlib.import_module("jvlang.agent_rpc.rpc_xhs_monitor")
    ready, error = await mod._ensure_state_file(
        str(state_dir / "xhs_xhsn_state.json"),
        "xhsn",
        {"browser_mode": "hidden"},
    )

    assert ready is False
    assert "小红书未登录" in error


@pytest.mark.asyncio
async def test_verify_account_platforms_limits_browser_verify(tmp_path, monkeypatch):
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    (state_dir / "3e3e_czy_state.json").write_text("{}", encoding="utf-8")
    _write_valid_xhs_state(state_dir / "xhs_xhsn_state.json")

    config = types.ModuleType("config")
    config.STATE_DIR = str(state_dir)
    config.TAOBAO_STATE_FILE = str(state_dir / "taobao_state.json")
    config.WEIXIN_STATE_FILE = str(state_dir / "weixin_state.json")
    config.SHIPINHAO_STATE_FILE = str(state_dir / "shipinhao_state.json")
    config.XHS_STATE_FILE = str(state_dir / "xiaohongshu_state.json")
    config.XHS_NOTE_STATE_FILE = str(state_dir / "xhs_note_state.json")
    config.DOUDIAN_STATE_FILE = str(state_dir / "doudian_state.json")
    config.QIANNIU_STATE_FILE = str(state_dir / "qianniu_state.json")
    config.E3E3_STATE_FILE = str(state_dir / "3e3e_state.json")
    config.PINDUODUO_STATE_FILE = str(state_dir / "pinduoduo_state.json")

    def get_state_file(platform_code, account_name=None):
        if account_name:
            return str(state_dir / f"{platform_code}_{account_name}_state.json")
        return str(state_dir / f"{platform_code}_state.json")

    config.get_state_file = get_state_file
    config.BROWSER_CHANNEL = "msedge"
    monkeypatch.setitem(sys.modules, "config", config)

    mod = importlib.import_module("jvlang.agent_rpc.rpc_get_login_status")
    calls = []

    async def fake_browser_verify(platform_code, url, state_file):
        calls.append((platform_code, url, state_file))
        return True

    monkeypatch.setattr(mod, "_browser_verify", fake_browser_verify)

    result = await mod.rpc_get_login_status({
        "platforms": ["3e3e", "xhs"],
        "verify": True,
        "verify_platforms": False,
        "verify_accounts": True,
        "verify_account_platforms": ["3e3e"],
        "account_names": {"3e3e": ["czy"], "xhs": ["xhsn"]},
    })

    assert result["3e3e_czy"] is True
    assert result["xhs_xhsn"] is True
    assert calls == [("3e3e", "https://www.3e3e.cn/user/login", str(state_dir / "3e3e_czy_state.json"))]
