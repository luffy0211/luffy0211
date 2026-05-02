# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['agent_main.py'],
    pathex=[],
    binaries=[],
    datas=[('config.py', '.'), ('utils', 'utils'), ('login', 'login'), ('crawler', 'crawler'), ('uploader', 'uploader'), ('ai', 'ai'), ('anti_detect', 'anti_detect'), ('server\\services', 'server\\services'), ('state', 'state')],
    hiddenimports=['playwright', 'playwright.async_api', 'websockets', 'aiohttp', 'openpyxl', 'playwright_stealth', 'PIL', 'PIL.Image', 'PIL.JpegImagePlugin', 'PIL.PngImagePlugin', 'piexif', 'config', 'utils', 'utils.browser', 'utils.excel', 'utils.image', 'utils.logger', 'login', 'login.taobao_login', 'login.weixin_login', 'login.shipinhao_login', 'login.doudian_login', 'login.qianniu_login', 'login.e3e3_login', 'login.xiaohongshu_login', 'login.xhs_note_login', 'crawler', 'crawler.tmall_crawler', 'uploader', 'uploader.weixin_uploader', 'uploader.shipinhao_uploader', 'uploader.doudian_uploader', 'uploader.xiaohongshu_uploader', 'uploader.qianniu_uploader', 'uploader.xhs_note_publisher', 'ai', 'ai.api_client', 'ai.image_utils', 'ai.note_copywriter', 'ai.scene_composer', 'ai.virtual_tryon', 'anti_detect', 'anti_detect.canvas_defense', 'anti_detect.exif', 'anti_detect.fingerprint', 'anti_detect.human_input', 'anti_detect.stealth', 'anti_detect.warmup', 'server.services.crawler_service', 'server.services.uploader_service'],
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
