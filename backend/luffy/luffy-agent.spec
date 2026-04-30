# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['agent_main.py'],
    pathex=[],
    binaries=[],
    datas=[('config.py', '.'), ('utils', 'utils'), ('login', 'login'), ('crawler', 'crawler'), ('uploader', 'uploader'), ('server\\services', 'server\\services'), ('state', 'state')],
    hiddenimports=['playwright', 'playwright.async_api', 'websockets', 'aiohttp', 'openpyxl', 'playwright_stealth', 'config', 'utils', 'utils.browser', 'utils.excel', 'utils.image', 'utils.logger', 'login', 'login.taobao_login', 'login.weixin_login', 'login.shipinhao_login', 'login.doudian_login', 'login.qianniu_login', 'login.e3e3_login', 'login.xiaohongshu_login', 'crawler', 'crawler.tmall_crawler', 'uploader', 'uploader.weixin_uploader', 'uploader.shipinhao_uploader', 'uploader.doudian_uploader', 'uploader.xiaohongshu_uploader', 'uploader.qianniu_uploader', 'server.services.crawler_service', 'server.services.uploader_service'],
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
    name='luffy-agent',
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
