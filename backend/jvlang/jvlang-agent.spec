# -*- mode: python ; coding: utf-8 -*-
# v1.1.0：onefile 单 exe 分发（客户双击即用）；含 VERSION；collect_submodules playwright

import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules


hidden = (
    collect_submodules("playwright")
    + collect_submodules("aiohttp")
    + collect_submodules("cloakbrowser")
    + collect_submodules("camoufox")
    + collect_submodules("PIL")
    + [
        "websockets", "openpyxl", "bs4", "lxml", "requests",
        "hot_reload",
        "runtime_paths",
        "jvlang.runtime_paths",
        "sqlalchemy",
        "aiosqlite",
        "pydantic",
    ]
)

package_datas = (
    collect_data_files("apify_fingerprint_datapoints")
    + collect_data_files("camoufox")
    + collect_data_files("cloakbrowser")
    + collect_data_files("language_tags")
    + collect_data_files("PIL")
)


a = Analysis(
    ['agent_main.py'],
    pathex=[os.path.abspath("."), os.path.abspath("..")],
    binaries=[],
    datas=[
        ('hot_reload.py', '.'),
        ('runtime_paths.py', '.'),
        ('..\\..\\VERSION', '.'),
        ('..\\..\\EXE_VERSION', '.'),
    ] + package_datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=2,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='jvlang-agent',
    debug=False,
    bootloader_ignore_signals=False,
    strip=True,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
