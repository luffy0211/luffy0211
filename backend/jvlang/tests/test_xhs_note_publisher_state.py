import importlib
import os


publisher = importlib.import_module("jvlang.uploader.xhs_note_publisher")


def test_resolve_state_file_prefers_existing_working_directory_state(monkeypatch, tmp_path):
    cwd = tmp_path / "workdir"
    state_dir = cwd / "state"
    state_dir.mkdir(parents=True)
    state_file = state_dir / "xhs_note_state.json"
    state_file.write_text("{}", encoding="utf-8")

    monkeypatch.chdir(cwd)
    monkeypatch.setattr(publisher, "DEFAULT_STATE", str(tmp_path / "missing" / "xhs_note_state.json"))

    resolved = publisher._resolve_state_file()

    assert resolved == os.path.realpath(state_file)


def test_state_candidates_include_localappdata_jvlang_state(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LocalAppData"))

    candidates = publisher._state_candidates()

    assert os.path.realpath(
        tmp_path / "LocalAppData" / "Jvlang" / "state" / "xhs_note_state.json"
    ) in candidates


def test_clean_note_tags_strips_hash_whitespace_and_duplicates():
    tags = ["#童装", " 上新 ", "#小 马", "", "#童装", None]

    assert publisher._clean_note_tags(tags) == ["童装", "上新", "小马"]
