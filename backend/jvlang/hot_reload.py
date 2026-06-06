"""
Agent module hot-reload — Import Hook + module download + crash protection.

HotReloadFinder intercepts imports BEFORE PyInstaller FrozenImporter,
loading the latest modules from the hot-reload directory on disk.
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
import urllib.request
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from typing import Optional

logger = logging.getLogger("jvlang.hot_reload")

API_PREFIX = "/api/jvlang"
ENCRYPTED_MODULE_SUFFIX = ".pye"
ENCRYPTED_MODULE_MAGIC = b"JVLMOD1\n"
ENCRYPTED_MODULE_KEY = (
    os.getenv("JVLANG_MODULE_KEY", "").encode("utf-8")
    or b"jvlang-agent-module-key-2026-06"
)

try:
    from jvlang.runtime_paths import get_agent_manifest_path, get_agent_modules_dir
except ImportError:
    from runtime_paths import get_agent_manifest_path, get_agent_modules_dir


def _xor_crypt(data: bytes, key: bytes = ENCRYPTED_MODULE_KEY) -> bytes:
    if not key:
        raise RuntimeError("missing module encryption key")
    key_len = len(key)
    return bytes(byte ^ key[idx % key_len] for idx, byte in enumerate(data))


def decrypt_module_source(data: bytes) -> str:
    if not data.startswith(ENCRYPTED_MODULE_MAGIC):
        raise ValueError("invalid encrypted module header")
    compressed = _xor_crypt(data[len(ENCRYPTED_MODULE_MAGIC):])
    return zlib.decompress(compressed).decode("utf-8")


class EncryptedModuleLoader(importlib.abc.Loader):
    def __init__(self, fullname: str, path: str, is_package: bool = False):
        self.fullname = fullname
        self.path = path
        self._is_package = is_package

    def create_module(self, spec):
        return None

    def is_package(self, fullname: str) -> bool:
        return self._is_package

    def exec_module(self, module):
        with open(self.path, "rb") as f:
            source = decrypt_module_source(f.read())
        module.__file__ = self.path
        module.__loader__ = self
        module.__package__ = self.fullname if self._is_package else self.fullname.rpartition(".")[0]
        if self._is_package:
            module.__path__ = [os.path.dirname(self.path)]
        code = compile(source, self.path, "exec")
        exec(code, module.__dict__)


class HotReloadFinder(importlib.abc.MetaPathFinder):
    """Intercept imports before FrozenImporter, load from hot-reload dir first."""

    def __init__(self, module_dir: str):
        self._dir = module_dir
        self._known: set[str] = set()
        self._index(module_dir)

    def _index(self, root: str, prefix: str = ""):
        for name in os.listdir(root):
            if name == "__pycache__":
                continue
            path = os.path.join(root, name)
            if name.endswith((".py", ".pyc", ENCRYPTED_MODULE_SUFFIX)) and os.path.isfile(path):
                if name.endswith(".py"):
                    modname = name[:-3]
                elif name.endswith(".pyc"):
                    modname = name[:-4]
                else:
                    modname = name[: -len(ENCRYPTED_MODULE_SUFFIX)]
                full = f"{prefix}{modname}" if prefix else modname
                self._known.add(full)
            elif os.path.isdir(path):
                has_init = any(
                    os.path.isfile(os.path.join(path, f"__init__{suffix}"))
                    for suffix in (".py", ".pyc", ENCRYPTED_MODULE_SUFFIX)
                )
                if has_init:
                    full = f"{prefix}{name}" if prefix else name
                    self._known.add(full)
                    self._index(path, f"{full}.")
                else:
                    new_prefix = f"{prefix}{name}." if prefix else f"{name}."
                    self._index(path, new_prefix)

    def find_spec(self, fullname: str, path=None, target=None):
        if fullname not in self._known:
            return None
        if fullname in sys.modules:
            return None

        import importlib.util as _util
        parts = fullname.split(".")
        py_path = os.path.join(self._dir, *parts) + ".py"
        pyc_path = os.path.join(self._dir, *parts) + ".pyc"
        pye_path = os.path.join(self._dir, *parts) + ENCRYPTED_MODULE_SUFFIX
        pkg_init = os.path.join(self._dir, *parts, "__init__.py")
        pkg_init_pyc = os.path.join(self._dir, *parts, "__init__.pyc")
        pkg_init_pye = os.path.join(self._dir, *parts, f"__init__{ENCRYPTED_MODULE_SUFFIX}")

        if os.path.isfile(py_path):
            return _util.spec_from_file_location(fullname, py_path)
        if os.path.isfile(pyc_path):
            loader = importlib.machinery.SourcelessFileLoader(fullname, pyc_path)
            return _util.spec_from_loader(fullname, loader, origin=pyc_path)
        if os.path.isfile(pye_path):
            loader = EncryptedModuleLoader(fullname, pye_path)
            return _util.spec_from_loader(fullname, loader, origin=pye_path)
        if os.path.isfile(pkg_init):
            spec = _util.spec_from_file_location(
                fullname, pkg_init,
                submodule_search_locations=[os.path.dirname(pkg_init)]
            )
            return spec
        if os.path.isfile(pkg_init_pyc):
            loader = importlib.machinery.SourcelessFileLoader(fullname, pkg_init_pyc)
            return _util.spec_from_loader(
                fullname, loader, origin=pkg_init_pyc, is_package=True
            )
        if os.path.isfile(pkg_init_pye):
            loader = EncryptedModuleLoader(fullname, pkg_init_pye, is_package=True)
            return _util.spec_from_loader(
                fullname, loader, origin=pkg_init_pye, is_package=True
            )
        return None


def _modules_dir() -> Path:
    return get_agent_modules_dir()


def _manifest_path() -> str:
    return str(get_agent_manifest_path())


def get_modules_dir() -> Path:
    return _modules_dir()


def get_manifest_path() -> Path:
    return get_agent_manifest_path()


def _env_flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


def get_update_server_base_url() -> str:
    return (
        os.getenv("JVLANG_UPDATE_SERVER_URL", "").strip()
        or os.getenv("JVLANG_SERVER_URL", "").strip()
        or "https://jvlangai.com"
    ).rstrip("/")


def read_manifest(path: Optional[str] = None) -> dict:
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


def record_startup(manifest_path: str, version: str, sha256: str = "") -> None:
    m = read_manifest(manifest_path)
    history = m.setdefault("version_history", {})
    entry = history.setdefault(version, {"crash_count": 0})
    # 不再递增 crash_count — 只有 record_crash() 才会递增
    entry["last_start_attempt"] = datetime.now().isoformat()
    m["active_version"] = version
    if sha256:
        m["module_sha256"] = sha256
    write_manifest(manifest_path, m)


def record_crash(manifest_path: str, version: str) -> None:
    """仅在进程异常崩溃时递增 crash_count，正常重连不计数。"""
    m = read_manifest(manifest_path)
    entry = m.get("version_history", {}).get(version, {})
    if not entry:
        logger.warning("[hot-reload] record_crash: version %s not in history, cannot record", version)
        return
    entry["crash_count"] = entry.get("crash_count", 0) + 1
    entry["last_crash"] = datetime.now().isoformat()
    m.setdefault("version_history", {})[version] = entry
    write_manifest(manifest_path, m)


def confirm_alive(manifest_path: str, version: str) -> None:
    m = read_manifest(manifest_path)
    entry = m.get("version_history", {}).get(version, {})
    if not entry:
        m.setdefault("version_history", {})[version] = entry
    entry["crash_count"] = 0
    entry["last_alive_confirmed"] = datetime.now().isoformat()
    write_manifest(manifest_path, m)


def check_crash_loop(manifest_path: str, version: str) -> bool:
    m = read_manifest(manifest_path)
    entry = m.get("version_history", {}).get(version, {})
    return entry.get("crash_count", 0) >= 3


def get_fallback_version(manifest_path: str, current_version: str) -> Optional[str]:
    """Return latest version with crash_count=0 (not current), for rollback."""
    m = read_manifest(manifest_path)
    history = m.get("version_history", {})
    candidates = []
    for v, entry in history.items():
        if v != current_version and entry.get("crash_count", 0) == 0:
            candidates.append(v)
    if candidates:
        candidates.sort(key=_parse_version)
        return candidates[-1]
    return None


def cleanup_old_versions(keep: int = 2) -> None:
    """Keep the most recent N versions, delete older directories."""
    base = _modules_dir()
    if not base.exists():
        return
    versions = sorted(
        [d.name for d in base.iterdir() if d.is_dir() and d.name.startswith("v")],
        key=_parse_version,
        reverse=True,
    )
    for vname in versions[keep:]:
        path = base / vname
        try:
            shutil.rmtree(path)
            logger.info("[hot-reload] cleaned old version: %s", vname)
        except OSError:
            logger.warning("[hot-reload] failed to clean: %s", vname)


def check_disk_space(min_free_mb: int = 200) -> bool:
    """Check if there is enough disk space for modules. Returns False if low."""
    try:
        usage = shutil.disk_usage(_modules_dir())
        free_mb = usage.free / (1024 * 1024)
        if free_mb < 500:
            logger.warning("[hot-reload] low disk space: %.0fMB", free_mb)
        if free_mb < min_free_mb:
            cleanup_old_versions(keep=1)
            usage = shutil.disk_usage(_modules_dir())
            free_mb = usage.free / (1024 * 1024)
            if free_mb < min_free_mb:
                logger.error("[hot-reload] critically low disk: %.0fMB, skipping module download", free_mb)
                return False
        return True
    except OSError as e:
        logger.warning("[hot-reload] disk usage check failed: %s, proceeding anyway", e)
        return True


def _parse_version(version_str: str) -> tuple:
    try:
        return tuple(int(x) for x in str(version_str).strip().split("."))
    except ValueError:
        return (0,)


def _version_newer(server: str, local: str) -> bool:
    return _parse_version(server) > _parse_version(local)


async def _http_get_json(path: str) -> dict:
    import aiohttp
    url = f"{get_update_server_base_url()}{API_PREFIX}{path}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                return await resp.json()
    except Exception as e:
        logger.warning("[hot-reload] aiohttp json failed: %s, using urllib fallback", e)
        return await asyncio.to_thread(_urllib_get_json, url, 10)


def _urllib_get_json(url: str, timeout: int) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "jvlang-agent"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
    return json.loads(data.decode("utf-8"))


def _urllib_download(url: str, timeout: int) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "jvlang-agent"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


async def _download_file(url: str, dest: str, expected_sha256: str) -> bool:
    """Download file and verify SHA256. Returns True on success."""
    import aiohttp
    try:
        try:
            timeout = aiohttp.ClientTimeout(total=120, connect=15)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(url) as resp:
                    if resp.status != 200:
                        logger.error("[hot-reload] download HTTP %s: %s", resp.status, url)
                        return False
                    data = await resp.read()
        except Exception as e:
            logger.warning("[hot-reload] aiohttp download failed: %s, using urllib fallback", e)
            data = await asyncio.to_thread(_urllib_download, url, 120)

        actual_sha256 = hashlib.sha256(data).hexdigest()
        if actual_sha256 != expected_sha256:
            logger.error(
                "[hot-reload] SHA256 mismatch! expected=%s... actual=%s...",
                expected_sha256[:16], actual_sha256[:16],
            )
            return False

        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as f:
            f.write(data)
        logger.info("[hot-reload] downloaded: %d bytes -> %s", len(data), dest)
        return True
    except Exception as e:
        logger.error("[hot-reload] download error: %s", e)
        return False


async def ensure_modules_loaded(update_channel: str = "stable") -> Optional[str]:
    """Download and extract hot-reload modules. Returns module dir path or None.

    Called by agent_main.py before ws_loop. On failure, returns None
    (caller may fall back to cached or built-in modules).
    """
    if _env_flag("JVLANG_DISABLE_HOT_RELOAD") or _env_flag("JVLANG_AGENT_DISABLE_HOT_RELOAD"):
        logger.info("[hot-reload] disabled by env, using built-in modules")
        return None

    # 1. Get module version info from ECS
    channel_param = f"?channel={update_channel}" if update_channel != "stable" else ""
    try:
        version_info = await _http_get_json(f"/agent/version{channel_param}")
    except Exception as e:
        logger.warning("[hot-reload] failed to get version info: %s, using cache", e)
        version_info = {}

    module_version = version_info.get("module_version", "")
    module_url = version_info.get("module_url", "")
    module_sha256 = version_info.get("module_sha256", "")
    min_exe_version = version_info.get("min_exe_version", "")

    if not module_version or not module_url:
        logger.info("[hot-reload] no module version configured on ECS, using built-in")
        return None

    # 2. Check min_exe_version
    try:
        from agent_main import VERSION as EXE_VERSION
    except ImportError:
        EXE_VERSION = "0.0.0"

    if min_exe_version and _version_newer(min_exe_version, EXE_VERSION):
        logger.warning(
            "[hot-reload] module requires EXE >= %s, current EXE = %s, using cache",
            min_exe_version, EXE_VERSION,
        )
        manifest = read_manifest()
        cached = manifest.get("active_version")
        if cached:
            cached_dir = _modules_dir() / cached
            if cached_dir.is_dir():
                return str(cached_dir)
        return None

    # 3. Check local cache (version + SHA256)
    base_dir = _modules_dir()
    manifest_path = _manifest_path()
    manifest = read_manifest(manifest_path)
    active_version = manifest.get("active_version")
    cached_sha256 = manifest.get("module_sha256", "")

    if active_version == module_version:
        active_dir = base_dir / module_version
        if active_dir.is_dir():
            if cached_sha256 != module_sha256:
                logger.info("[hot-reload] SHA256 changed for version %s, re-downloading", module_version)
            else:
                logger.info("[hot-reload] modules up to date: %s", module_version)
                return str(active_dir)

    # 4. Check disk space
    if not check_disk_space():
        cached_dir = base_dir / active_version if active_version else None
        if cached_dir and cached_dir.is_dir():
            return str(cached_dir)
        return None

    # 5. Download module zip
    zip_dest = str(base_dir / f"module-{module_version}.zip")
    extract_dir = base_dir / module_version

    for attempt in range(2):
        ok = await _download_file(module_url, zip_dest, module_sha256)
        if ok:
            break
        if attempt == 0:
            logger.warning("[hot-reload] download failed, retrying in 1s...")
            await asyncio.sleep(1)
    else:
        logger.error("[hot-reload] download failed after retries, using cache")
        cached_dir = base_dir / active_version if active_version else None
        if cached_dir and cached_dir.is_dir():
            return str(cached_dir)
        return None

    # 6. Extract
    try:
        if extract_dir.exists():
            shutil.rmtree(extract_dir)
        extract_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_dest, "r") as zf:
            zf.extractall(extract_dir)
        logger.info("[hot-reload] extracted modules to: %s", extract_dir)
    except (zipfile.BadZipFile, OSError) as e:
        logger.error("[hot-reload] extraction failed: %s, using cache", e)
        cached_dir = base_dir / active_version if active_version else None
        if cached_dir and cached_dir.is_dir():
            return str(cached_dir)
        return None
    finally:
        try:
            os.remove(zip_dest)
        except OSError:
            pass

    # 7. Update manifest and clean old versions
    record_startup(manifest_path, module_version, module_sha256)
    cleanup_old_versions(keep=1)

    return str(extract_dir)
