"""Path safety helpers — prevent directory traversal via user-supplied upload_ids."""
from __future__ import annotations

import os
from typing import Optional


_BACKEND_DIR = os.path.dirname(os.path.dirname(__file__))
UPLOAD_DIR = os.path.realpath(os.path.join(_BACKEND_DIR, "uploads"))
OUTPUT_DIR = os.path.realpath(os.path.join(_BACKEND_DIR, "outputs"))


def safe_join(root: str, *parts: str) -> Optional[str]:
    """Join path parts under `root`, ensuring the result stays inside `root`.

    Returns the absolute realpath if safe, None if the path escapes `root` via
    `..`, absolute paths, symlinks, etc. Also returns None for empty parts.
    """
    root_abs = os.path.realpath(root)
    try:
        candidate = os.path.realpath(os.path.join(root_abs, *[p.lstrip("/") for p in parts if p]))
    except Exception:
        return None
    if not candidate:
        return None
    # Strict containment — must be either root itself or nested under it
    try:
        common = os.path.commonpath([root_abs, candidate])
    except ValueError:
        return None  # Different drives on Windows etc.
    if common != root_abs:
        return None
    return candidate


def safe_upload_path(upload_id: str) -> Optional[str]:
    """Resolve user-supplied upload_id (relative to uploads/) and verify it's
    inside uploads/ and is an existing file. Returns None on any violation."""
    if not upload_id or not isinstance(upload_id, str):
        return None
    p = safe_join(UPLOAD_DIR, upload_id)
    if p and os.path.isfile(p):
        return p
    return None


def safe_output_path(rel_url: str) -> Optional[str]:
    """Resolve a /outputs/foo.png style URL (or just 'foo.png') to absolute path,
    verifying containment and file existence."""
    if not rel_url or not isinstance(rel_url, str):
        return None
    # strip "/outputs/" prefix if present
    rel = rel_url
    if rel.startswith("/outputs/"):
        rel = rel[len("/outputs/"):]
    elif rel.startswith("outputs/"):
        rel = rel[len("outputs/"):]
    p = safe_join(OUTPUT_DIR, rel)
    if p and os.path.isfile(p):
        return p
    return None
