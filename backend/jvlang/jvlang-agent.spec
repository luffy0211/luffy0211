# -*- mode: python ; coding: utf-8 -*-
# v1.1.0：onefile 单 exe 分发（客户双击即用）；含 VERSION；collect_submodules playwright

from PyInstaller.utils.hooks import collect_submodules


hidden = (
    collect_submodules("playwright")
    + collect_submodules("aiohttp")
    + collect_submodules("utils")
    + collect_submodules("login")
    + collect_submodules("crawler")
    + collect_submodules("uploader")
    + collect_submodules("jvlang.services")
    + collect_submodules("jvlang.ai")
    + collect_submodules("jvlang.agent_scripts")
    + [
        "websockets", "openpyxl", "bs4", "lxml", "requests",
        "config",
    ]
)


a = Analysis(
    ['agent_main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('config.py', '.'),
        ('utils', 'utils'),
        ('login', 'login'),
        ('crawler', 'crawler'),
        ('uploader', 'uploader'),
        ('services', 'jvlang\\services'),
        ('ai', 'jvlang\\ai'),
        ('agent_scripts', 'agent_scripts'),
        ('..\\..\\VERSION', '.'),
    ],
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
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
    strip=False,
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
