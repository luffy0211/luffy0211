import importlib.util
import shutil
from pathlib import Path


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
