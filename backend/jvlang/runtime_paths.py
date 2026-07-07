"""Agent runtime path helpers.

The packaged Agent can run from different folders for different customers or
test instances. Keep mutable runtime files under one configurable root so
parallel Agents do not share browser profiles or hot-reload module caches.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _expand_path(value: str) -> Path:
    return Path(os.path.expandvars(value)).expanduser()


def get_agent_runtime_dir() -> Path:
    value = os.getenv("JVLANG_AGENT_RUNTIME_DIR", "").strip()
    if value:
        return _expand_path(value)

    if sys.platform == "win32":
        local_app_data = os.getenv("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / "Jvlang"
        return Path.home() / "AppData" / "Local" / "Jvlang"

    return Path.home() / ".jvlang"


def get_agent_modules_dir() -> Path:
    value = (
        os.getenv("JVLANG_AGENT_MODULES_DIR", "").strip()
        or os.getenv("JVLANG_MODULES_DIR", "").strip()
    )
    if value:
        return _expand_path(value)
    return get_agent_runtime_dir() / "modules"


def get_agent_manifest_path() -> Path:
    return get_agent_modules_dir() / "manifest.json"


def get_agent_edge_profile_dir() -> Path:
    value = (
        os.getenv("JVLANG_AGENT_EDGE_PROFILE_DIR", "").strip()
        or os.getenv("JVLANG_EDGE_PROFILE_DIR", "").strip()
    )
    if value:
        return _expand_path(value)
    return get_agent_runtime_dir() / "edge-profile"
