from pathlib import Path


def test_resolve_3e3e_state_file_prefers_account_state(tmp_path, monkeypatch):
    from jvlang.services import crawler_service

    state_dir = tmp_path / "state"
    state_dir.mkdir()
    account_state = state_dir / "3e3e_czy_state.json"
    account_state.write_text("{}", encoding="utf-8")

    monkeypatch.setattr(crawler_service, "STATE_DIR", str(state_dir))
    monkeypatch.setattr(crawler_service, "E3E3_STATE_FILE", str(state_dir / "3e3e_state.json"))
    monkeypatch.setattr(
        crawler_service,
        "get_state_file",
        lambda platform, account_name: str(state_dir / f"{platform}_{account_name}_state.json"),
    )

    assert Path(crawler_service._resolve_3e3e_state_file("czy")) == account_state


def test_resolve_3e3e_state_file_uses_single_discovered_account(tmp_path, monkeypatch):
    from jvlang.services import crawler_service

    state_dir = tmp_path / "state"
    state_dir.mkdir()
    account_state = state_dir / "3e3e_czy_state.json"
    account_state.write_text("{}", encoding="utf-8")

    monkeypatch.setattr(crawler_service, "STATE_DIR", str(state_dir))
    monkeypatch.setattr(crawler_service, "E3E3_STATE_FILE", str(state_dir / "3e3e_state.json"))

    assert Path(crawler_service._resolve_3e3e_state_file()) == account_state
