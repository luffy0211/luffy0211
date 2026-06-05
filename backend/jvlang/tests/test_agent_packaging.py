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
