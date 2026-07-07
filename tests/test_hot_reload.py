"""HotReloadFinder and manifest management unit tests"""
import os
import sys
import json
import tempfile
import pytest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend", "jvlang"))

from hot_reload import HotReloadFinder, read_manifest, write_manifest


class TestHotReloadFinder:
    """Test the custom import hook"""

    def _create_module_tree(self, tmpdir, files: dict):
        """Create module file tree in temp directory. files: {relpath: content}"""
        for relpath, content in files.items():
            full = os.path.join(tmpdir, relpath)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as f:
                f.write(content)

    def test_index_flat_modules(self, tmp_path):
        """_index should correctly index .py files at root"""
        self._create_module_tree(str(tmp_path), {
            "config.py": "BROWSER_CHANNEL = 'msedge'",
            "other.py": "x = 1",
        })
        finder = HotReloadFinder(str(tmp_path))
        assert "config" in finder._known
        assert "other" in finder._known

    def test_index_packages(self, tmp_path):
        """_index should correctly index packages with __init__.py"""
        self._create_module_tree(str(tmp_path), {
            "uploader/__init__.py": "",
            "uploader/shipinhao_uploader.py": "def process(): pass",
        })
        finder = HotReloadFinder(str(tmp_path))
        assert "uploader" in finder._known
        assert "uploader.shipinhao_uploader" in finder._known

    def test_index_namespace_package(self, tmp_path):
        """_index should index namespace packages (no __init__.py in root, __init__.py in subdirs)"""
        self._create_module_tree(str(tmp_path), {
            "jvlang/config.py": "BROWSER_CHANNEL = 'msedge'",
            "jvlang/services/__init__.py": "",
            "jvlang/services/crawler_service.py": "def crawl(): pass",
        })
        finder = HotReloadFinder(str(tmp_path))
        # namespace package itself NOT registered
        assert "jvlang" not in finder._known
        # but submodules and subpackages ARE registered
        assert "jvlang.config" in finder._known
        assert "jvlang.services" in finder._known
        assert "jvlang.services.crawler_service" in finder._known

    def test_index_skips_pycache(self, tmp_path):
        """_index should skip __pycache__ directories"""
        self._create_module_tree(str(tmp_path), {
            "config.py": "x = 1",
            "__pycache__/config.cpython-311.pyc": "",
            "__pycache__/other.cpython-311.pyc": "",
        })
        finder = HotReloadFinder(str(tmp_path))
        assert "config" in finder._known
        assert "__pycache__" not in finder._known

    def test_find_spec_hit(self, tmp_path):
        """find_spec should return ModuleSpec for modules in hot-reload dir"""
        self._create_module_tree(str(tmp_path), {
            "config.py": "BROWSER_CHANNEL = 'msedge'",
        })
        finder = HotReloadFinder(str(tmp_path))
        spec = finder.find_spec("config", None)
        assert spec is not None
        assert spec.name == "config"
        assert spec.origin.endswith("config.py")

    def test_find_spec_miss(self, tmp_path):
        """find_spec should return None for modules not in hot-reload dir"""
        self._create_module_tree(str(tmp_path), {
            "config.py": "x = 1",
        })
        finder = HotReloadFinder(str(tmp_path))
        assert finder.find_spec("nonexistent", None) is None
        assert finder.find_spec("utils.browser", None) is None

    def test_find_spec_already_loaded(self, tmp_path):
        """find_spec should return None for modules already in sys.modules"""
        self._create_module_tree(str(tmp_path), {
            "config.py": "x = 1",
        })
        finder = HotReloadFinder(str(tmp_path))
        import types
        sys.modules["config"] = types.ModuleType("config")
        try:
            assert finder.find_spec("config", None) is None
        finally:
            del sys.modules["config"]

    def test_find_spec_subpackage(self, tmp_path):
        """find_spec should correctly find subpackage modules"""
        self._create_module_tree(str(tmp_path), {
            "jvlang/services/__init__.py": "",
            "jvlang/services/crawler_service.py": "def crawl(): return []",
        })
        finder = HotReloadFinder(str(tmp_path))
        spec = finder.find_spec("jvlang.services.crawler_service", None)
        assert spec is not None
        assert "crawler_service.py" in str(spec.origin)


class TestManifest:
    """Test manifest.json read/write"""

    def test_read_nonexistent(self, tmp_path):
        manifest_path = os.path.join(str(tmp_path), "manifest.json")
        result = read_manifest(manifest_path)
        assert result == {}

    def test_write_and_read(self, tmp_path):
        manifest_path = os.path.join(str(tmp_path), "manifest.json")
        data = {"active_version": "1.1.63", "version_history": {}}
        write_manifest(manifest_path, data)
        result = read_manifest(manifest_path)
        assert result == data

    def test_read_corrupted(self, tmp_path):
        manifest_path = os.path.join(str(tmp_path), "manifest.json")
        with open(manifest_path, "w") as f:
            f.write("{not valid json")
        result = read_manifest(manifest_path)
        assert result == {}


class TestCrashLoop:
    """Test crash loop detection and protection"""

    def test_crash_count_and_detection(self, tmp_path):
        manifest_path = os.path.join(str(tmp_path), "manifest.json")
        from hot_reload import record_startup, confirm_alive, check_crash_loop

        # 1st startup
        record_startup(manifest_path, "1.1.63")
        m = read_manifest(manifest_path)
        assert m["version_history"]["1.1.63"]["crash_count"] == 1
        assert not check_crash_loop(manifest_path, "1.1.63")

        # 2nd startup
        record_startup(manifest_path, "1.1.63")
        assert not check_crash_loop(manifest_path, "1.1.63")

        # 3rd startup → triggers crash loop detection
        record_startup(manifest_path, "1.1.63")
        assert check_crash_loop(manifest_path, "1.1.63")

        # confirm alive → resets count
        confirm_alive(manifest_path, "1.1.63")
        m = read_manifest(manifest_path)
        assert m["version_history"]["1.1.63"]["crash_count"] == 0
        assert not check_crash_loop(manifest_path, "1.1.63")

    def test_get_fallback_version(self, tmp_path):
        manifest_path = os.path.join(str(tmp_path), "manifest.json")
        from hot_reload import record_startup, confirm_alive, get_fallback_version

        # Set up two versions, 1.1.62 is stable (crash_count=0), 1.1.63 crashes
        record_startup(manifest_path, "1.1.62")
        confirm_alive(manifest_path, "1.1.62")
        record_startup(manifest_path, "1.1.63")
        record_startup(manifest_path, "1.1.63")
        record_startup(manifest_path, "1.1.63")

        fallback = get_fallback_version(manifest_path, "1.1.63")
        assert fallback == "1.1.62"

        # No fallback available
        fallback2 = get_fallback_version(manifest_path, "1.1.62")
        assert fallback2 is None
