# -*- mode: python ; coding: utf-8 -*-
# v1.1.0：onefile 单 exe 分发（客户双击即用）；含 VERSION；collect_submodules playwright

from PyInstaller.utils.hooks import collect_submodules


hidden = (
    collect_submodules("playwright")
    + collect_submodules("aiohttp")
    + [
        "websockets", "openpyxl", "bs4", "lxml", "requests",
        "config",
        "utils", "utils.browser", "utils.excel", "utils.image", "utils.logger",
        "login", "login.taobao_login", "login.weixin_login", "login.shipinhao_login",
        "login.doudian_login", "login.qianniu_login", "login.e3e3_login",
        "login.xiaohongshu_login", "login.xhs_note_login", "login.pinduoduo_login",
        "crawler", "crawler.tmall_crawler",
        "uploader", "uploader.weixin_uploader", "uploader.shipinhao_uploader",
        "uploader.doudian_uploader", "uploader.xiaohongshu_uploader",
        "uploader.qianniu_uploader", "uploader.xhs_note_publisher",
        "jvlang.services.crawler_service", "jvlang.services.uploader_service",
        "jvlang.agent_scripts.txt33update",
        "jvlang.agent_scripts.txt33",
        "jvlang.ai.image_utils",
        "jvlang.database",
        "jvlang.models",
        "sqlalchemy",
        "aiosqlite",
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
        ('VERSION', '.'),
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
