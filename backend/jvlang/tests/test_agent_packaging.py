import importlib.util
import shutil
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[3]


def test_agent_build_scripts_install_pillow():
    ps1 = (ROOT / "backend" / "jvlang" / "build_agent.ps1").read_text(encoding="utf-8")
    bat = (ROOT / "backend" / "jvlang" / "build_agent.bat").read_text(encoding="utf-8")

    assert " Pillow " in ps1
    assert " Pillow " in bat


def test_agent_spec_collects_pil_submodules():
    spec = (ROOT / "backend" / "jvlang" / "jvlang-agent.spec").read_text(encoding="utf-8")

    assert 'collect_submodules("PIL")' in spec


def test_agent_check_validates_pillow_import():
    agent_main = (ROOT / "backend" / "jvlang" / "agent_main.py").read_text(encoding="utf-8")

    assert "from PIL import Image" in agent_main


def test_agent_startup_does_not_block_on_browser_warmup():
    agent_main = (ROOT / "backend" / "jvlang" / "agent_main.py").read_text(encoding="utf-8")

    assert "asyncio.create_task(_warmup_browser_background())" in agent_main
    assert "Browser warmup will run in background" in agent_main
    assert "BrowserSession.get(), timeout=90" not in agent_main
    assert "get_manifest_path()" in agent_main
    assert "get_modules_dir()" in agent_main


def test_agent_spec_includes_runtime_paths_module():
    spec = (ROOT / "backend" / "jvlang" / "jvlang-agent.spec").read_text(encoding="utf-8")

    assert '"runtime_paths"' in spec
    assert "('runtime_paths.py', '.')" in spec


def test_agent_spec_does_not_include_stale_weixin_hidden_imports():
    spec = (ROOT / "backend" / "jvlang" / "jvlang-agent.spec").read_text(encoding="utf-8")

    assert '"login.shipinhao_login"' in spec
    assert '"uploader.shipinhao_uploader"' in spec
    assert "login.weixin_login" not in spec
    assert "uploader.weixin_uploader" not in spec


def test_agent_dotenv_loader_accepts_utf8_bom():
    agent_main = (ROOT / "backend" / "jvlang" / "agent_main.py").read_text(encoding="utf-8")

    assert 'encoding="utf-8-sig"' in agent_main


def _load_config_module(config_path: Path, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, config_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_hot_reload_config_uses_agent_base_env(tmp_path, monkeypatch):
    module_dir = tmp_path / "Jvlang" / "modules" / "2.0.140"
    module_dir.mkdir(parents=True)
    shutil.copy2(ROOT / "backend" / "jvlang" / "config.py", module_dir / "config.py")

    agent_base = tmp_path / "agent-base"
    (agent_base / "state").mkdir(parents=True)
    monkeypatch.setenv("JVLANG_AGENT_BASE_DIR", str(agent_base))

    config = _load_config_module(module_dir / "config.py", "hot_config_env_test")

    assert Path(config.PROJECT_DIR) == agent_base
    assert Path(config.get_state_file("3e3e", "czy")) == agent_base / "state" / "3e3e_czy_state.json"


def test_hot_reload_config_uses_agent_cwd_when_env_absent(tmp_path, monkeypatch):
    module_dir = tmp_path / "Jvlang" / "modules" / "2.0.140"
    module_dir.mkdir(parents=True)
    shutil.copy2(ROOT / "backend" / "jvlang" / "config.py", module_dir / "config.py")

    agent_base = tmp_path / "agent-base"
    (agent_base / "state").mkdir(parents=True)
    monkeypatch.delenv("JVLANG_AGENT_BASE_DIR", raising=False)
    monkeypatch.chdir(agent_base)

    config = _load_config_module(module_dir / "config.py", "hot_config_cwd_test")

    assert Path(config.STATE_DIR) == agent_base / "state"
    assert Path(config.get_state_file("3e3e", "czy")) == agent_base / "state" / "3e3e_czy_state.json"


def test_hot_reload_config_default_edge_profile_uses_runtime_dir(tmp_path, monkeypatch):
    module_dir = tmp_path / "Jvlang" / "modules" / "2.0.140"
    module_dir.mkdir(parents=True)
    shutil.copy2(ROOT / "backend" / "jvlang" / "config.py", module_dir / "config.py")

    runtime_dir = tmp_path / "runtime"
    monkeypatch.setenv("JVLANG_AGENT_RUNTIME_DIR", str(runtime_dir))
    monkeypatch.delenv("JVLANG_EDGE_PROFILE_DIR", raising=False)
    monkeypatch.delenv("JVLANG_AGENT_EDGE_PROFILE_DIR", raising=False)

    config = _load_config_module(module_dir / "config.py", "hot_config_runtime_test")

    assert Path(config.AGENT_EDGE_PROFILE_DIR) == runtime_dir / "edge-profile"


def test_hot_reload_paths_follow_runtime_dir(tmp_path, monkeypatch):
    from jvlang import hot_reload

    runtime_dir = tmp_path / "runtime"
    monkeypatch.setenv("JVLANG_AGENT_RUNTIME_DIR", str(runtime_dir))
    monkeypatch.delenv("JVLANG_MODULES_DIR", raising=False)
    monkeypatch.delenv("JVLANG_AGENT_MODULES_DIR", raising=False)

    assert hot_reload.get_modules_dir() == runtime_dir / "modules"
    assert hot_reload.get_manifest_path() == runtime_dir / "modules" / "manifest.json"


def test_hot_reload_update_server_url_is_dynamic(monkeypatch):
    from jvlang import hot_reload

    monkeypatch.setenv("JVLANG_SERVER_URL", "http://127.0.0.1:8000")
    monkeypatch.delenv("JVLANG_UPDATE_SERVER_URL", raising=False)
    assert hot_reload.get_update_server_base_url() == "http://127.0.0.1:8000"

    monkeypatch.setenv("JVLANG_UPDATE_SERVER_URL", "http://updates.local")
    assert hot_reload.get_update_server_base_url() == "http://updates.local"


@pytest.mark.asyncio
async def test_hot_reload_can_be_disabled(monkeypatch):
    from jvlang import hot_reload

    async def fail_if_called(_path):
        raise AssertionError("hot reload should not query update metadata when disabled")

    monkeypatch.setenv("JVLANG_DISABLE_HOT_RELOAD", "1")
    monkeypatch.setattr(hot_reload, "_http_get_json", fail_if_called)

    assert await hot_reload.ensure_modules_loaded("stable") is None
