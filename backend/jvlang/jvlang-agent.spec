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
        "agent_rpc",
        "agent_rpc.rpc_schemas",
        "agent_rpc.rpc_3e3e_selection",
        "agent_rpc.rpc_after_sale_query",
        "agent_rpc.rpc_crawl_url",
        "agent_rpc.rpc_content_monitor",
        "agent_rpc.rpc_doudian_monitor",
        "agent_rpc.rpc_get_login_status",
        "agent_rpc.rpc_login",
        "agent_rpc.rpc_logout",
        "agent_rpc.rpc_publish_note",
        "agent_rpc.rpc_tracking_export",
        "agent_rpc.rpc_upload_batch",
        "jvlang.ai.image_utils",
        "jvlang.ai.note_prompts",
        "agent_rpc.rpc_generate_note",
        "agent_rpc.rpc_generate_images",
        "agent_rpc.rpc_xhs_monitor",
        "agent_rpc.rpc_qianniu_monitor",
        "agent_rpc.rpc_pinduoduo_monitor",
        "agent_rpc.rpc_shipinhao_monitor",
        "jvlang.database",
        "jvlang.models",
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
        ('config.py', '.'),
        ('utils', 'utils'),
        ('login', 'login'),
        ('crawler', 'crawler'),
        ('uploader', 'uploader'),
        ('services', 'jvlang\\services'),
        ('ai', 'jvlang\\ai'),
        ('agent_scripts', 'agent_scripts'),
        ('agent_rpc', 'agent_rpc'),
        ('..\\..\\VERSION', '.'),
        ('..\\..\\EXE_VERSION', '.'),
    ] + package_datas,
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
