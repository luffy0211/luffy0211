# Agent 模块热更新 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 Agent EXE 的频繁变动代码从 85MB 全量 OTA 改为 ~200KB 模块热更新，业务代码零改动。

**Architecture:** ECS 端扩展 `/agent/version` API 返回模块版本/download URL/SHA256。Agent 端新增 HotReloadFinder（sys.meta_path hook）在启动时下载最新 .py 模块 zip，解压到 `%LOCALAPPDATA%/Jvlang/modules/v{version}/`，FrozenImporter 前的 import 拦截确保热加载模块优先。update channel（beta/stable）实现测试隔离。crash_count 计数器实现崩溃循环自动回退。

**Tech Stack:** Python 3.11, PyInstaller, aiohttp, OSS (oss2), Playwright

---

## File Structure

| File | Action | Responsibility |
|------|--------|---------------|
| `backend/jvlang/hot_reload.py` | **Create** | HotReloadFinder + manifest 管理 + 模块下载/校验 |
| `backend/jvlang/agent_main.py` | **Modify** | 集成 hot_reload 模块，调整 import 时序，update channel |
| `backend/jvlang/routers/agent.py` | **Modify** | `/version` 端点扩展 module_* 字段 + channel 参数 |
| `build_modules.py` | **Create** | 模块打包 → OSS 上传 → ECS 版本更新 |
| `MODULE_RELEASE.json` | **Create** | ECS 上的模块版本元数据 |
| `tests/test_hot_reload.py` | **Create** | HotReloadFinder + manifest + crash 保护单元测试 |

---

### Task 1: ECS Backend — 扩展 /agent/version 端点

**Files:**
- Modify: `backend/jvlang/routers/agent.py:35-49`
- Create: `MODULE_RELEASE.json`

- [ ] **Step 1: 读取 MODULE_RELEASE.json 的工具函数**

在 `agent.py` 顶部区域（`_VERSION_PATH` 定义附近）添加：

```python
import json as _json

_MODULE_RELEASE_PATH = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "MODULE_RELEASE.json")
)
_MODULE_RELEASE_BETA_PATH = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "MODULE_RELEASE_BETA.json")
)

def _read_module_release(channel: str) -> dict:
    """读取模块发布元数据。channel='beta' 读 BETA 文件，否则读正式文件。"""
    path = _MODULE_RELEASE_BETA_PATH if channel == "beta" else _MODULE_RELEASE_PATH
    try:
        with open(path, "r", encoding="utf-8") as f:
            return _json.load(f)
    except Exception:
        return {}
```

- [ ] **Step 2: 修改 agent_version 端点**

将现有函数替换为：

```python
@router.get("/version")
async def agent_version(channel: str = "stable"):
    """返回当前 agent 最新版本号、下载地址、和热加载模块信息。
    
    channel=stable（默认）: 生产版本
    channel=beta: 测试版本
    """
    version = "0.0.0"
    version_path = _VERSION_PATH
    if channel == "beta":
        beta_path = os.path.join(os.path.dirname(_VERSION_PATH), "VERSION_BETA")
        if os.path.exists(beta_path):
            version_path = beta_path
    try:
        with open(version_path, "r", encoding="utf-8") as f:
            version = f.read().strip()
    except Exception:
        logger.exception("Failed to read VERSION file")

    download_url_env = "AGENT_DOWNLOAD_URL"
    if channel == "beta":
        download_url_env = "AGENT_BETA_DOWNLOAD_URL"
    download_url = os.getenv(
        download_url_env,
        "https://jvlangai-downloads.oss-cn-hangzhou.aliyuncs.com/jvlang-agent.exe",
    )
    
    # 热加载模块信息（可选字段，老 EXE 忽略）
    module_info = _read_module_release(channel)
    return {
        "version": version,
        "download_url": download_url,
        **{k: v for k, v in module_info.items() if v},
    }
```

- [ ] **Step 3: 创建 MODULE_RELEASE.json 模板**

在仓库根目录创建 `MODULE_RELEASE.json`：

```json
{
  "module_version": "",
  "module_url": "",
  "module_sha256": "",
  "min_exe_version": ""
}
```

四个字段初始为空字符串。`build_modules.py` 首次运行后填入实际值。
老 EXE 收到空 `module_version` → 跳过模块检查 → 行为不变。

- [ ] **Step 4: 本地验证 API 返回**

```bash
cd backend && uvicorn main:app --reload --port 8000
# 新终端:
curl http://localhost:8000/api/jvlang/agent/version
# → {"version":"1.1.62","download_url":"...","module_version":"","module_url":"","module_sha256":"","min_exe_version":""}
```

确认新增字段存在但为空（兼容老 EXE）。

- [ ] **Step 5: Commit**

```bash
git add backend/jvlang/routers/agent.py MODULE_RELEASE.json
git commit -m "feat(agent): extend /version with module hot-reload fields and channel support"
```

---

### Task 2: HotReloadFinder — 自定义 Import Hook

**Files:**
- Create: `backend/jvlang/hot_reload.py`
- Create: `tests/test_hot_reload.py`

- [ ] **Step 1: 编写 HotReloadFinder 测试**

创建 `tests/test_hot_reload.py`：

```python
"""HotReloadFinder 和 manifest 管理单元测试"""
import os
import sys
import json
import tempfile
import pytest
from pathlib import Path

# 确保 backend/jvlang 在 path 中（测试运行在项目根目录）
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend", "jvlang"))

from hot_reload import HotReloadFinder, read_manifest, write_manifest


class TestHotReloadFinder:
    """测试自定义 import hook"""

    def _create_module_tree(self, tmpdir, files: dict):
        """在临时目录创建模块文件树。files: {相对路径: 内容}"""
        for relpath, content in files.items():
            full = os.path.join(tmpdir, relpath)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as f:
                f.write(content)

    def test_index_flat_modules(self, tmpdir):
        """_index 应正确索引根目录下的 .py 文件"""
        self._create_module_tree(tmpdir, {
            "config.py": "BROWSER_CHANNEL = 'msedge'",
            "other.py": "x = 1",
        })
        finder = HotReloadFinder(str(tmpdir))
        assert "config" in finder._known
        assert "other" in finder._known

    def test_index_packages(self, tmpdir):
        """_index 应正确索引含 __init__.py 的包"""
        self._create_module_tree(tmpdir, {
            "uploader/__init__.py": "",
            "uploader/shipinhao_uploader.py": "def process(): pass",
        })
        finder = HotReloadFinder(str(tmpdir))
        assert "uploader" in finder._known
        assert "uploader.shipinhao_uploader" in finder._known

    def test_index_namespace_package(self, tmpdir):
        """_index 应正确索引不含 __init__.py 的命名空间包（如 jvlang/）"""
        self._create_module_tree(tmpdir, {
            "jvlang/config.py": "BROWSER_CHANNEL = 'msedge'",
            "jvlang/services/__init__.py": "",
            "jvlang/services/crawler_service.py": "def crawl(): pass",
        })
        finder = HotReloadFinder(str(tmpdir))
        # 命名空间包自身不注册
        assert "jvlang" not in finder._known
        # 但子模块和子包应注册
        assert "jvlang.config" in finder._known
        assert "jvlang.services" in finder._known
        assert "jvlang.services.crawler_service" in finder._known

    def test_index_skips_pycache(self, tmpdir):
        """_index 应跳过 __pycache__ 目录"""
        self._create_module_tree(tmpdir, {
            "config.py": "x = 1",
            "__pycache__/config.cpython-311.pyc": "",
            "__pycache__/other.cpython-311.pyc": "",
        })
        finder = HotReloadFinder(str(tmpdir))
        assert "config" in finder._known
        # __pycache__ 中的模块不应被注册为独立模块
        assert "__pycache__" not in finder._known

    def test_find_spec_hit(self, tmpdir):
        """find_spec 应对热加载目录中存在的模块返回 ModuleSpec"""
        self._create_module_tree(tmpdir, {
            "config.py": "BROWSER_CHANNEL = 'msedge'",
        })
        finder = HotReloadFinder(str(tmpdir))
        spec = finder.find_spec("config", None)
        assert spec is not None
        assert spec.name == "config"
        assert spec.origin.endswith("config.py")

    def test_find_spec_miss(self, tmpdir):
        """find_spec 应对不存在的模块返回 None"""
        self._create_module_tree(tmpdir, {
            "config.py": "x = 1",
        })
        finder = HotReloadFinder(str(tmpdir))
        assert finder.find_spec("nonexistent", None) is None
        assert finder.find_spec("utils.browser", None) is None

    def test_find_spec_already_loaded(self, tmpdir):
        """find_spec 应对已在 sys.modules 中的模块返回 None"""
        self._create_module_tree(tmpdir, {
            "config.py": "x = 1",
        })
        finder = HotReloadFinder(str(tmpdir))
        # 模拟已加载
        import types
        sys.modules["config"] = types.ModuleType("config")
        try:
            assert finder.find_spec("config", None) is None
        finally:
            del sys.modules["config"]

    def test_find_spec_subpackage(self, tmpdir):
        """find_spec 应正确找到子包模块"""
        self._create_module_tree(tmpdir, {
            "jvlang/services/__init__.py": "",
            "jvlang/services/crawler_service.py": "def crawl(): return []",
        })
        finder = HotReloadFinder(str(tmpdir))
        spec = finder.find_spec("jvlang.services.crawler_service", None)
        assert spec is not None
        assert "crawler_service.py" in str(spec.origin)


class TestManifest:
    """测试 manifest.json 读写"""

    def test_read_nonexistent(self, tmpdir):
        manifest_path = os.path.join(tmpdir, "manifest.json")
        result = read_manifest(manifest_path)
        assert result == {}

    def test_write_and_read(self, tmpdir):
        manifest_path = os.path.join(tmpdir, "manifest.json")
        data = {"active_version": "1.1.63", "version_history": {}}
        write_manifest(manifest_path, data)
        result = read_manifest(manifest_path)
        assert result == data

    def test_read_corrupted(self, tmpdir):
        manifest_path = os.path.join(tmpdir, "manifest.json")
        with open(manifest_path, "w") as f:
            f.write("{not valid json")
        result = read_manifest(manifest_path)
        assert result == {}

    def test_crash_count_logic(self, tmpdir):
        """验证崩溃计数逻辑"""
        manifest_path = os.path.join(tmpdir, "manifest.json")
        from hot_reload import record_startup, confirm_alive, check_crash_loop

        # 首次启动
        record_startup(manifest_path, "1.1.63")
        m = read_manifest(manifest_path)
        assert m["version_history"]["1.1.63"]["crash_count"] == 1
        assert not check_crash_loop(manifest_path, "1.1.63")

        # 第 2 次
        record_startup(manifest_path, "1.1.63")
        assert not check_crash_loop(manifest_path, "1.1.63")

        # 第 3 次 → 触发
        record_startup(manifest_path, "1.1.63")
        assert check_crash_loop(manifest_path, "1.1.63")

        # 存活确认 → 重置
        confirm_alive(manifest_path, "1.1.63")
        m = read_manifest(manifest_path)
        assert m["version_history"]["1.1.63"]["crash_count"] == 0
        assert not check_crash_loop(manifest_path, "1.1.63")
```

- [ ] **Step 2: 运行测试确认失败**

```bash
cd C:/Users/Administrator/Desktop/ecom-image-optimizer
python -m pytest tests/test_hot_reload.py -v
```
预期：全部 FAIL（ModuleNotFoundError: No module named 'hot_reload'）

- [ ] **Step 3: 实现 hot_reload.py**

创建 `backend/jvlang/hot_reload.py`：

```python
"""
Agent 模块热更新 — Import Hook + 模块下载 + 崩溃保护。

HotReloadFinder: 在 PyInstaller FrozenImporter 之前拦截 import，
优先从热加载目录加载最新模块。配合 ensure_modules_loaded() 使用。
"""
from __future__ import annotations

import asyncio
import hashlib
import importlib.abc
import importlib.machinery
import json
import logging
import os
import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("jvlang.hot_reload")

SERVER_BASE_URL = os.getenv("JVLANG_SERVER_URL", "https://jvlangai.com")
API_PREFIX = "/api/jvlang"

# ── HotReloadFinder ──────────────────────────────────────────────────────────


class HotReloadFinder(importlib.abc.MetaPathFinder):
    """在 FrozenImporter 之前拦截 import，优先从热加载目录加载模块。"""

    def __init__(self, module_dir: str):
        self._dir = module_dir
        self._known: set[str] = set()
        self._index(module_dir)

    def _index(self, root: str, prefix: str = ""):
        for name in os.listdir(root):
            if name == "__pycache__":
                continue
            path = os.path.join(root, name)
            if name.endswith(".py") and os.path.isfile(path):
                modname = name[:-3]
                full = f"{prefix}{modname}" if prefix else modname
                self._known.add(full)
            elif os.path.isdir(path):
                has_init = os.path.isfile(os.path.join(path, "__init__.py"))
                if has_init:
                    full = f"{prefix}{name}" if prefix else name
                    self._known.add(full)
                    self._index(path, f"{full}.")
                else:
                    new_prefix = f"{prefix}{name}." if prefix else f"{name}."
                    self._index(path, new_prefix)

    def find_spec(self, fullname: str, path, target=None):
        if fullname not in self._known:
            return None
        if fullname in sys.modules:
            return None

        parts = fullname.split(".")
        py_path = os.path.join(self._dir, *parts) + ".py"
        pkg_init = os.path.join(self._dir, *parts, "__init__.py")

        if os.path.isfile(py_path):
            loader = importlib.machinery.SourceFileLoader(fullname, py_path)
            return importlib.machinery.ModuleSpec(fullname, loader)
        elif os.path.isfile(pkg_init):
            loader = importlib.machinery.SourceFileLoader(fullname, pkg_init)
            pkg_dir = os.path.dirname(pkg_init)
            return importlib.machinery.ModuleSpec(
                fullname, loader, submodule_search_locations=[pkg_dir]
            )
        return None


# ── Manifest 管理 ────────────────────────────────────────────────────────────


def _modules_dir() -> Path:
    localappdata = os.environ.get("LOCALAPPDATA", os.path.expanduser("~\\AppData\\Local"))
    return Path(localappdata) / "Jvlang" / "modules"


def _manifest_path() -> str:
    return str(_modules_dir() / "manifest.json")


def read_manifest(path: str = None) -> dict:
    if path is None:
        path = _manifest_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def write_manifest(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def record_startup(manifest_path: str, version: str) -> None:
    m = read_manifest(manifest_path)
    history = m.setdefault("version_history", {})
    entry = history.setdefault(version, {"crash_count": 0})
    entry["crash_count"] += 1
    entry["last_start_attempt"] = datetime.now().isoformat()
    m["active_version"] = version
    write_manifest(manifest_path, m)


def confirm_alive(manifest_path: str, version: str) -> None:
    m = read_manifest(manifest_path)
    entry = m.get("version_history", {}).get(version, {})
    entry["crash_count"] = 0
    entry["last_alive_confirmed"] = datetime.now().isoformat()
    write_manifest(manifest_path, m)


def check_crash_loop(manifest_path: str, version: str) -> bool:
    m = read_manifest(manifest_path)
    entry = m.get("version_history", {}).get(version, {})
    return entry.get("crash_count", 0) >= 3


def get_fallback_version(manifest_path: str, current_version: str) -> str | None:
    """返回 crash_count=0 的最新版本（非当前版本），用于崩溃回退。"""
    m = read_manifest(manifest_path)
    history = m.get("version_history", {})
    candidates = []
    for v, entry in history.items():
        if v != current_version and entry.get("crash_count", 0) == 0:
            candidates.append(v)
    if candidates:
        candidates.sort()
        return candidates[-1]
    return None


def cleanup_old_versions(keep: int = 2) -> None:
    """保留最近 N 个版本，删除更早的目录。blocked 版本也删除。"""
    base = _modules_dir()
    if not base.exists():
        return
    versions = sorted(
        [d.name for d in base.iterdir() if d.is_dir() and d.name.startswith("v")],
        reverse=True,
    )
    for vname in versions[keep:]:
        path = base / vname
        try:
            shutil.rmtree(path)
            logger.info(f"[hot-reload] 清理旧版本: {vname}")
        except Exception:
            logger.warning(f"[hot-reload] 清理失败: {vname}")


def check_disk_space(min_free_mb: int = 200) -> bool:
    """检查模块目录所在磁盘剩余空间是否足够。返回 False 表示空间不足。"""
    try:
        import shutil as _shutil
        usage = _shutil.disk_usage(_modules_dir())
        free_mb = usage.free / (1024 * 1024)
        if free_mb < 500:
            logger.warning(f"[hot-reload] 磁盘空间低: {free_mb:.0f}MB")
        if free_mb < min_free_mb:
            cleanup_old_versions(keep=1)
            usage = _shutil.disk_usage(_modules_dir())
            free_mb = usage.free / (1024 * 1024)
            if free_mb < min_free_mb:
                logger.error(f"[hot-reload] 磁盘空间严重不足: {free_mb:.0f}MB，跳过模块下载")
                return False
        return True
    except Exception:
        return True  # 无法检查时继续尝试


# ── 模块下载与加载 ───────────────────────────────────────────────────────────


async def _http_get_json(path: str) -> dict:
    import aiohttp
    url = f"{SERVER_BASE_URL}{API_PREFIX}{path}"
    async with aiohttp.ClientSession() as session:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            return await resp.json()


async def _download_file(url: str, dest: str, expected_sha256: str) -> bool:
    """下载文件并校验 SHA256。返回 True 表示成功。"""
    import aiohttp
    try:
        timeout = aiohttp.ClientTimeout(total=120, connect=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url) as resp:
                if resp.status != 200:
                    logger.error(f"[hot-reload] 下载失败 HTTP {resp.status}: {url}")
                    return False
                data = await resp.read()

        actual_sha256 = hashlib.sha256(data).hexdigest()
        if actual_sha256 != expected_sha256:
            logger.error(
                f"[hot-reload] SHA256 不匹配!"
                f" expected={expected_sha256[:16]}..."
                f" actual={actual_sha256[:16]}..."
            )
            return False

        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as f:
            f.write(data)
        logger.info(f"[hot-reload] 下载完成: {len(data)} bytes → {dest}")
        return True
    except Exception as e:
        logger.error(f"[hot-reload] 下载异常: {e}")
        return False


async def ensure_modules_loaded(update_channel: str = "stable") -> str | None:
    """确保热加载模块已下载并解压。返回模块目录路径，失败返回 None。

    由 agent_main.py 在 ws_loop 之前调用。
    """
    # 1. 获取 ECS 模块版本信息
    channel_param = f"?channel={update_channel}" if update_channel != "stable" else ""
    try:
        version_info = await _http_get_json(f"/agent/version{channel_param}")
    except Exception as e:
        logger.warning(f"[hot-reload] 获取版本信息失败: {e}，使用本地缓存")
        version_info = {}

    module_version = version_info.get("module_version", "")
    module_url = version_info.get("module_url", "")
    module_sha256 = version_info.get("module_sha256", "")
    min_exe_version = version_info.get("min_exe_version", "")

    if not module_version or not module_url:
        logger.info("[hot-reload] ECS 未配置模块版本，使用 EXE 内置模块")
        return None

    # 2. 检查 min_exe_version
    from agent_main import VERSION as EXE_VERSION
    if min_exe_version:
        if _version_newer(min_exe_version, EXE_VERSION):
            logger.warning(
                f"[hot-reload] 模块需要 EXE >= {min_exe_version}，"
                f"当前 EXE = {EXE_VERSION}，使用缓存版本"
            )
            manifest = read_manifest()
            cached = manifest.get("active_version")
            if cached:
                cached_dir = _modules_dir() / cached
                if cached_dir.is_dir():
                    return str(cached_dir)
            return None

    # 3. 检查本地缓存
    base_dir = _modules_dir()
    manifest_path = _manifest_path()
    manifest = read_manifest(manifest_path)
    active_version = manifest.get("active_version")

    if active_version == module_version:
        active_dir = base_dir / module_version
        if active_dir.is_dir():
            logger.info(f"[hot-reload] 模块已是最新: {module_version}")
            return str(active_dir)

    # 4. 检查磁盘空间
    if not check_disk_space():
        cached_dir = base_dir / active_version if active_version else None
        if cached_dir and cached_dir.is_dir():
            return str(cached_dir)
        return None

    # 5. 下载模块 zip
    zip_dest = str(base_dir / f"module-{module_version}.zip")
    extract_dir = base_dir / module_version

    # 重试 1 次
    for attempt in range(2):
        ok = await _download_file(module_url, zip_dest, module_sha256)
        if ok:
            break
        if attempt == 0:
            logger.warning(f"[hot-reload] 下载失败，1 秒后重试...")
            await asyncio.sleep(1)
    else:
        logger.error("[hot-reload] 下载失败(已重试)，使用缓存版本")
        cached_dir = base_dir / active_version if active_version else None
        if cached_dir and cached_dir.is_dir():
            return str(cached_dir)
        return None

    # 6. 解压
    try:
        if extract_dir.exists():
            shutil.rmtree(extract_dir)
        extract_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_dest, "r") as zf:
            zf.extractall(extract_dir)
        logger.info(f"[hot-reload] 模块解压完成: {extract_dir}")
    except Exception as e:
        logger.error(f"[hot-reload] 解压失败: {e}，使用缓存版本")
        cached_dir = base_dir / active_version if active_version else None
        if cached_dir and cached_dir.is_dir():
            return str(cached_dir)
        return None
    finally:
        try:
            os.remove(zip_dest)
        except Exception:
            pass

    # 7. 更新 manifest
    record_startup(manifest_path, module_version)
    cleanup_old_versions(keep=2)

    return str(extract_dir)


def _version_newer(server: str, local: str) -> bool:
    """server > local 返回 True。"""
    try:
        sv = tuple(int(x) for x in str(server).strip().split("."))
        lv = tuple(int(x) for x in str(local).strip().split("."))
        return sv > lv
    except Exception:
        return False
```

- [ ] **Step 4: 运行测试确认通过**

```bash
python -m pytest tests/test_hot_reload.py -v
```
预期：全部 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/jvlang/hot_reload.py tests/test_hot_reload.py
git commit -m "feat(hot-reload): HotReloadFinder + manifest + module download logic"
```

---

### Task 3: Agent Main — 集成 HotReload

**Files:**
- Modify: `backend/jvlang/agent_main.py:1-608`

- [ ] **Step 1: 修改 agent_main.py import 区域**

在现有 import 之后、`_read_version_at_startup()` 之前添加：

```python
# ── 热更新模块 ──
from hot_reload import (
    HotReloadFinder,
    ensure_modules_loaded,
    read_manifest,
    record_startup,
    confirm_alive,
    check_crash_loop,
    get_fallback_version,
    cleanup_old_versions,
)
UPDATE_CHANNEL = os.getenv("JVLANG_UPDATE_CHANNEL", "stable")
```

- [ ] **Step 2: 修改 check_for_update() 使用 channel**

将原有 `http_request("GET", "/agent/version")` 行改为：

```python
channel_param = f"?channel={UPDATE_CHANNEL}" if UPDATE_CHANNEL != "stable" else ""
resp = await http_request("GET", f"/agent/version{channel_param}")
```

- [ ] **Step 3: 修改 main() 函数 — 添加模块加载步骤**

在 `main()` 中，设备配对之后、ws_loop 之前，插入模块加载逻辑。

找到 `while True:` 循环中的这段代码：
```python
        try:
            # 第二步：WebSocket 长连接
            await ws_loop(agent_token)
```

替换为：
```python
        try:
            # 第二步：加载热更新模块
            module_dir = None
            try:
                module_dir = await ensure_modules_loaded(UPDATE_CHANNEL)
            except Exception as e:
                logger.warning(f"[main] 模块加载失败，使用 EXE 内置版本: {e}")

            # 检查崩溃循环
            manifest_path = os.path.join(
                os.environ.get("LOCALAPPDATA", os.path.expanduser("~\\AppData\\Local")),
                "Jvlang", "modules", "manifest.json"
            )
            active_version = read_manifest(manifest_path).get("active_version", "")
            fallback_version = None

            if active_version and check_crash_loop(manifest_path, active_version):
                logger.error(f"[main] 检测到崩溃循环! version={active_version}")
                fallback_version = get_fallback_version(manifest_path, active_version)
                if fallback_version:
                    logger.warning(f"[main] 自动回退到 {fallback_version}")
                    module_dir = str(
                        Path(os.environ.get("LOCALAPPDATA", os.path.expanduser("~\\AppData\\Local")))
                        / "Jvlang" / "modules" / fallback_version
                    )
                    if not os.path.isdir(module_dir):
                        module_dir = None
                else:
                    logger.warning("[main] 无可用旧版本，使用 EXE 内置模块")
                    module_dir = None

            # 注册 HotReloadFinder
            if module_dir:
                sys.meta_path.insert(0, HotReloadFinder(module_dir))
                logger.info(f"[main] HotReloadFinder 已注册: {module_dir}")

            # 准备 30 秒后生存确认
            version_to_confirm = active_version

            # 第三步：加载业务模块（此时 HotReloadFinder 已就位）
            from agent_rpc import RPC_METHODS  # noqa: E402  ← 关键：import 必须在 HotReloadFinder 注册后

            # 第四步：WebSocket 长连接
            await ws_loop(agent_token)
```

注意：需要找到并移除现有的 `from agent_rpc import RPC_METHODS` 行（约第 216 行）。该行在文件顶部附近的 import 区域。

- [ ] **Step 4: 添加生存确认**

在 `ws_loop` 成功连接后（或 Agent 启动后 30 秒），确认模块存活。

在 `ws_loop` 的 `logger.info("WebSocket 已连接！等待任务指令...")` 之后添加：

```python
                # 模块存活确认（30 秒后）
                if version_to_confirm:
                    async def _confirm():
                        await asyncio.sleep(30)
                        confirm_alive(manifest_path, version_to_confirm)
                        logger.info(f"[main] 模块存活确认: {version_to_confirm}")
                    asyncio.create_task(_confirm())
```

- [ ] **Step 5: 处理 import 失败回退**

在 `from agent_rpc import RPC_METHODS` 周围添加 try/except：

```python
            # 第三步：加载业务模块
            try:
                from agent_rpc import RPC_METHODS  # noqa: E402
            except Exception as e:
                logger.error(f"[main] 业务模块 import 失败: {e}，回退 EXE 内置版本")
                # 移除 HotReloadFinder
                for i, finder in enumerate(sys.meta_path):
                    if isinstance(finder, HotReloadFinder):
                        sys.meta_path.pop(i)
                        break
                # 重新 import（走 FrozenImporter）
                from agent_rpc import RPC_METHODS  # noqa: E402
```

- [ ] **Step 6: Commit**

```bash
git add backend/jvlang/agent_main.py
git commit -m "feat(agent): integrate HotReloadFinder + crash protection + update channel"
```

---

### Task 4: build_modules.py — 模块打包部署脚本

**Files:**
- Create: `build_modules.py`

- [ ] **Step 1: 创建 build_modules.py**

在仓库根目录创建 `build_modules.py`：

```python
"""打包热加载模块 → 上传 OSS → 更新 ECS module_version

用法:
    python build_modules.py                      # 部署到 stable channel
    python build_modules.py --channel beta       # 部署到 beta channel
    python build_modules.py --version 1.1.64     # 指定版本号
    python build_modules.py --dry-run            # 仅打包校验，不上传
    python build_modules.py --check-only         # 仅校验 import 完整性
"""
import os
import sys
import json
import hashlib
import shutil
import tempfile
import zipfile
import subprocess
import ast
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SOURCE_DIR = os.path.join(SCRIPT_DIR, "backend", "jvlang")

# 热加载模块的文件列表（相对于 SOURCE_DIR）
HOT_RELOAD_FILES = [
    "config.py",
    "agent_rpc/__init__.py",
    "agent_rpc/rpc_crawl_url.py",
    "agent_rpc/rpc_3e3e_selection.py",
    "agent_rpc/rpc_upload_batch.py",
    "agent_rpc/rpc_login.py",
    "agent_rpc/rpc_get_login_status.py",
    "agent_rpc/rpc_tracking_export.py",
    "agent_rpc/rpc_after_sale_query.py",
    "agent_rpc/rpc_logout.py",
    "agent_rpc/rpc_publish_note.py",
    "agent_rpc/rpc_doudian_monitor.py",
    "uploader/__init__.py",
    "uploader/weixin_uploader.py",
    "uploader/shipinhao_uploader.py",
    "uploader/xiaohongshu_uploader.py",
    "uploader/doudian_uploader.py",
    "uploader/qianniu_uploader.py",
    "uploader/pinduoduo_uploader.py",
    "uploader/xhs_note_publisher.py",
    "crawler/__init__.py",
    "crawler/tmall_crawler.py",
    "crawler/3e3e.py",
    "crawler/doudian_product_crawler.py",
    "login/__init__.py",
    "login/taobao_login.py",
    "login/weixin_login.py",
    "login/shipinhao_login.py",
    "login/doudian_login.py",
    "login/qianniu_login.py",
    "login/e3e3_login.py",
    "login/xiaohongshu_login.py",
    "login/xhs_note_login.py",
    "login/pinduoduo_login.py",
    "services/crawler_service.py",
    "services/uploader_service.py",
    "services/pricing.py",
    "ai/image_utils.py",
    "agent_scripts/txt33.py",
]

# 基础层模块（在 EXE 中，用于 import 校验时的豁免列表）
BASE_MODULES = {
    "utils", "utils.browser", "utils.logger", "utils.excel", "utils.image",
    "jvlang.utils", "jvlang.utils.browser", "jvlang.utils.logger",
    "jvlang.utils.excel", "jvlang.utils.image",
    "playwright", "playwright.async_api",
    "aiohttp", "websockets", "openpyxl", "bs4", "lxml", "requests",
    "asyncio", "json", "os", "sys", "time", "logging", "re", "pathlib",
    "importlib", "traceback", "hashlib", "subprocess", "secrets", "string",
    "platform", "datetime", "collections", "typing", "io", "shutil",
    "config", "jvlang.config",
    "sqlalchemy", "aiosqlite",
    "cloakbrowser", "camoufox",
}


def load_env():
    env = {}
    env_file = os.path.join(SCRIPT_DIR, ".env")
    try:
        for line in open(env_file, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    return env


def parse_imports(filepath: str) -> list[str]:
    """解析 Python 文件的 import 语句，返回模块名列表。"""
    imports = []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read())
    except SyntaxError as e:
        print(f"  [WARN] 语法错误 {filepath}: {e}")
        return imports
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)
    return imports


def validate_imports(build_dir: str) -> list[str]:
    """检查热加载模块中所有 import 是否可解析。返回错误列表。"""
    all_files = set()
    for root, dirs, files in os.walk(build_dir):
        for f in files:
            if f.endswith(".py"):
                all_files.add(os.path.relpath(os.path.join(root, f), build_dir).replace("\\", "/"))

    # 构建热加载层可解析的模块名集合
    hot_modules = set()
    for relpath in all_files:
        parts = relpath.replace("/", ".").replace(".py", "").split(".")
        for i in range(1, len(parts) + 1):
            hot_modules.add(".".join(parts[:i]))

    errors = []
    for root, dirs, files in os.walk(build_dir):
        for f in files:
            if not f.endswith(".py"):
                continue
            filepath = os.path.join(root, f)
            for imp in parse_imports(filepath):
                if imp in BASE_MODULES:
                    continue
                if imp in hot_modules:
                    continue
                # 检查是否是标准库
                if imp.split(".")[0] in sys.stdlib_module_names:
                    continue
                errors.append(f"{os.path.relpath(filepath, build_dir)}: cannot resolve import '{imp}'")
    return errors


def build_module_zip(version: str) -> tuple[str, str]:
    """构建模块 zip，返回 (zip_path, sha256_hex)。"""
    build_dir = tempfile.mkdtemp(prefix="module-build-")

    try:
        # 复制文件到根级别
        for relpath in HOT_RELOAD_FILES:
            src = os.path.join(SOURCE_DIR, relpath)
            dst = os.path.join(build_dir, relpath)
            if not os.path.exists(src):
                print(f"  [WARN] 文件不存在，跳过: {relpath}")
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)

        # config.py → jvlang/config.py（兼容 from jvlang.config import ...）
        jvlang_dir = os.path.join(build_dir, "jvlang")
        os.makedirs(jvlang_dir, exist_ok=True)
        shutil.copy2(os.path.join(build_dir, "config.py"), os.path.join(jvlang_dir, "config.py"))
        # jvlang/ 不创建 __init__.py（命名空间包）

        # services/ 和 ai/ 已经在根级别（相对于 jvlang/services/ 的路径）
        # 需要在 jvlang/ 下创建对应的符号链接或副本
        for subdir in ["services", "ai"]:
            src_sub = os.path.join(build_dir, subdir)
            dst_sub = os.path.join(jvlang_dir, subdir)
            if os.path.isdir(src_sub):
                if not os.path.isdir(dst_sub):
                    os.makedirs(dst_sub, exist_ok=True)
                    for item in os.listdir(src_sub):
                        s = os.path.join(src_sub, item)
                        d = os.path.join(dst_sub, item)
                        if os.path.isfile(s):
                            shutil.copy2(s, d)

        # agent_scripts → jvlang/agent_scripts
        agent_scripts_src = os.path.join(build_dir, "agent_scripts")
        agent_scripts_dst = os.path.join(jvlang_dir, "agent_scripts")
        if os.path.isdir(agent_scripts_src):
            os.makedirs(agent_scripts_dst, exist_ok=True)
            for item in os.listdir(agent_scripts_src):
                s = os.path.join(agent_scripts_src, item)
                d = os.path.join(agent_scripts_dst, item)
                if os.path.isfile(s):
                    shutil.copy2(s, d)

        # 确保 jvlang/services, jvlang/ai, jvlang/agent_scripts 有 __init__.py
        for subdir in ["services", "ai", "agent_scripts"]:
            init_file = os.path.join(jvlang_dir, subdir, "__init__.py")
            os.makedirs(os.path.dirname(init_file), exist_ok=True)
            if not os.path.exists(init_file):
                with open(init_file, "w") as f:
                    pass

        # 校验 jvlang/ 没有 __init__.py
        jvlang_init = os.path.join(jvlang_dir, "__init__.py")
        if os.path.exists(jvlang_init):
            os.remove(jvlang_init)
            print("  [FIX] 已移除 jvlang/__init__.py（必须为命名空间包）")

        # 完整性校验
        errors = validate_imports(build_dir)
        if errors:
            print("  [ERROR] import 完整性校验失败:")
            for err in errors:
                print(f"    - {err}")
            sys.exit(1)

        # 打包
        dist_dir = os.path.join(SCRIPT_DIR, "dist")
        os.makedirs(dist_dir, exist_ok=True)
        zip_path = os.path.join(dist_dir, f"module-{version}.zip")
        shutil.make_archive(zip_path[:-4], "zip", build_dir)

        # SHA256
        with open(zip_path, "rb") as f_zip:
            sha256 = hashlib.sha256(f_zip.read()).hexdigest()

        size_kb = os.path.getsize(zip_path) / 1024
        print(f"  Module zip: {zip_path} ({size_kb:.0f}KB, SHA256={sha256[:16]}...)")

        return zip_path, sha256

    finally:
        shutil.rmtree(build_dir)


def upload_to_oss(zip_path: str, version: str) -> str:
    """上传到 OSS，返回公网下载 URL。"""
    import oss2
    env = load_env()
    auth = oss2.Auth(env["OSS_ACCESS_KEY_ID"], env["OSS_ACCESS_KEY_SECRET"])
    endpoint = "https://oss-cn-hangzhou.aliyuncs.com"
    bucket = oss2.Bucket(auth, endpoint, "jvlangai-downloads", enable_crc=False)
    target = f"modules/module-{version}.zip"
    bucket.put_object_from_file(target, zip_path)
    url = f"https://jvlangai-downloads.oss-cn-hangzhou.aliyuncs.com/{target}"
    print(f"  OSS: {url}")
    return url


def update_ecs_release(channel: str, version: str, url: str, sha256: str, min_exe: str = ""):
    """更新 ECS 上的 MODULE_RELEASE.json"""
    release = {
        "module_version": version,
        "module_url": url,
        "module_sha256": sha256,
        "min_exe_version": min_exe,
    }

    filename = "MODULE_RELEASE.json" if channel == "stable" else f"MODULE_RELEASE_{channel.upper()}.json"
    local_path = os.path.join(SCRIPT_DIR, filename)
    with open(local_path, "w", encoding="utf-8") as f:
        json.dump(release, f, ensure_ascii=False, indent=2)
    print(f"  本地: {local_path}")

    # 通过 SSH 复制到 ECS
    ssh_alias = os.getenv("ECS_SSH_ALIAS", "jvlangai-ecs")
    remote_path = f"/root/ecom-image-optimizer/{filename}"
    result = subprocess.run(
        ["scp", local_path, f"{ssh_alias}:{remote_path}"],
        capture_output=True, text=True,
    )
    if result.returncode == 0:
        print(f"  ECS: {remote_path}")
    else:
        print(f"  [WARN] SCP 失败: {result.stderr.strip()}")
        print(f"  请手动复制 {local_path} 到 ECS {remote_path}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="构建并部署热加载模块")
    parser.add_argument("--version", help="模块版本号（默认读取 VERSION 文件）")
    parser.add_argument("--channel", default="stable", choices=["stable", "beta"])
    parser.add_argument("--dry-run", action="store_true", help="仅打包校验，不上传")
    parser.add_argument("--check-only", action="store_true", help="仅校验 import 完整性")
    parser.add_argument("--min-exe", default="", help="最低 EXE 版本要求")
    args = parser.parse_args()

    # 确定版本号
    if args.version:
        version = args.version
    else:
        version_file = os.path.join(SCRIPT_DIR, "VERSION")
        with open(version_file, "r", encoding="utf-8") as f:
            version = f.read().strip()
    print(f"Module version: {version} (channel={args.channel})")

    if args.check_only:
        build_dir = tempfile.mkdtemp(prefix="module-check-")
        try:
            for relpath in HOT_RELOAD_FILES:
                src = os.path.join(SOURCE_DIR, relpath)
                dst = os.path.join(build_dir, relpath)
                if os.path.exists(src):
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.copy2(src, dst)
            errors = validate_imports(build_dir)
            if errors:
                for e in errors:
                    print(f"  ERR: {e}")
                sys.exit(1)
            print("  OK: 所有 import 可解析")
        finally:
            shutil.rmtree(build_dir)
        return

    # 构建
    zip_path, sha256 = build_module_zip(version)

    if args.dry_run:
        print("  [DRY-RUN] 跳过上传和部署")
        return

    # 上传
    url = upload_to_oss(zip_path, version)

    # 更新 ECS
    update_ecs_release(args.channel, version, url, sha256, args.min_exe)

    print(f"\nDone! Module v{version} ({args.channel}) ready.")
    print(f"  客户端下次启动自动加载。")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 校验脚本语法**

```bash
python build_modules.py --check-only
```
预期：`OK: 所有 import 可解析` 或列出需要补充到 `BASE_MODULES` 的 import。

- [ ] **Step 3: 干跑测试**

```bash
python build_modules.py --dry-run
```
预期：成功生成 `dist/module-X.Y.Z.zip`，显示文件大小和 SHA256。

- [ ] **Step 4: Commit**

```bash
git add build_modules.py
git commit -m "feat: build_modules.py — module pack + OSS upload + ECS deploy"
```

---

### Task 4.5: Agent Main — module_health 事件上报

**Files:**
- Modify: `backend/jvlang/agent_main.py`

- [ ] **Step 1: 添加 send_health_event 函数**

在 `_handle_rpc` 函数之前添加：

```python
_ws_for_health: list = []  # 存储当前 WS 连接引用，用于健康上报

async def send_health_event(status: str, module_version: str, errors: list = None):
    """向 ECS 上报模块健康状态"""
    if not _ws_for_health:
        return
    ws = _ws_for_health[0]
    try:
        await ws.send(json.dumps({
            "kind": "event",
            "event": "module_health",
            "data": {
                "exe_version": VERSION,
                "module_version": module_version,
                "status": status,
                "errors": errors or [],
            }
        }, ensure_ascii=False))
    except Exception:
        pass
```

- [ ] **Step 2: 在 main() 中存储 WS 引用并发送健康事件**

在 `ws_loop` 连接成功后：

```python
                # 存储 WS 引用供健康上报
                _ws_for_health.clear()
                _ws_for_health.append(ws)
                
                # 上报模块健康状态
                health_status = "ok"
                health_errors = []
                if not module_dir:
                    health_status = "fallback_builtin"
                elif fallback_version:
                    health_status = "auto_rollback"
                    health_errors.append(f"crashed on {active_version}, rolled back to {fallback_version}")
                
                await send_health_event(health_status, active_version or "builtin", health_errors)
```

- [ ] **Step 3: Commit**

```bash
git add backend/jvlang/agent_main.py
git commit -m "feat(agent): module_health event reporting to ECS"
```

---

### Task 5: 端到端验证

**前提**: ECS 已部署新 agent.py, MODULE_RELEASE.json 已就位, build_modules.py 已部署过至少一次。

- [ ] **Step 1: Developer self-test checklist（手动）**

```
□ [ ] build_agent.bat 构建成功, --check smoke test 通过
□ [ ] build_modules.py 部署模块成功
□ [ ] 启动新 EXE, 日志显示 "HotReloadFinder 已注册: ..."
□ [ ] 日志显示 "模块存活确认: ..."
□ [ ] 触发 RPC（crawl 或 upload）, 功能正常
□ [ ] 部署有 bug 模块（如故意写错 import）→ Agent 回退内置模块
□ [ ] 部署正确模块 → Agent 恢复热加载
□ [ ] JVLANG_UPDATE_CHANNEL=beta → 走 beta 通道
□ [ ] 模拟磁盘空间不足 → 确认降级行为
□ [ ] 老 EXE (1.x) 启动 → 不受影响
□ [ ] 崩溃循环: 连续 3 次 → 自动回退
□ [ ] 清理 old versions → 只保留最近 2 个
```

- [ ] **Step 2: 记录验证结果到 JOURNAL.md**

---

### Task 6: 部署到 ECS

- [ ] **Step 1: 同步后端代码到 ECS**

```bash
# 在 ECS 上部署新的 agent.py
scp backend/jvlang/routers/agent.py jvlangai-ecs:/root/ecom-image-optimizer/backend/jvlang/routers/agent.py
ssh jvlangai-ecs "systemctl restart ecom-backend"
```

- [ ] **Step 2: 部署 MODULE_RELEASE.json 到 ECS**

```bash
scp MODULE_RELEASE.json jvlangai-ecs:/root/ecom-image-optimizer/MODULE_RELEASE.json
```

- [ ] **Step 3: 创建 VERSION_BETA 文件**

```bash
ssh jvlangai-ecs "echo '2.0.0' > /root/ecom-image-optimizer/VERSION_BETA"
```

- [ ] **Step 4: 验证 ECS API**

```bash
curl https://jvlangai.com/api/jvlang/agent/version
# → 应有 module_version, module_url, module_sha256 字段
curl "https://jvlangai.com/api/jvlang/agent/version?channel=beta"
# → 应返回 VERSION_BETA 的版本
```

- [ ] **Step 5: Commit**

```bash
git add MODULE_RELEASE.json
git commit -m "chore: MODULE_RELEASE.json + ECS deploy"
```
