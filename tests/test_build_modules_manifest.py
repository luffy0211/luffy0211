import build_modules


def test_browser_hot_reload_includes_utility_dependencies():
    files = set(build_modules.HOT_RELOAD_FILES)

    assert "utils/browser.py" in files
    assert "utils/logger.py" in files
    assert "utils/image.py" in files
    assert "utils/excel.py" in files
