$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$LUFFY_DIR = Split-Path -Parent $MyInvocation.MyCommand.Path
$VENV_DIR = Join-Path $LUFFY_DIR ".venv"
$PYTHON_EXE = Join-Path $VENV_DIR "Scripts\python.exe"
$PIP_EXE = Join-Path $VENV_DIR "Scripts\pip.exe"
$SYS_PYTHON = Join-Path $env:USERPROFILE ".local\bin\python3.11.exe"

Write-Host "============================================"
Write-Host "  Luffy Agent Build"
Write-Host "============================================"
Write-Host ""

# Step 0: Create venv if needed
if (-not (Test-Path $PYTHON_EXE)) {
    Write-Host "[0/4] Creating .venv ..."
    & $SYS_PYTHON -m venv $VENV_DIR
    if ($LASTEXITCODE -ne 0) { Write-Host "[ERR] venv creation failed"; Read-Host "Press Enter"; exit 1 }
    Write-Host "  venv created"
}

# Step 1: Install deps
Write-Host "[1/4] Installing dependencies..."
& $PIP_EXE install -q pyinstaller "websockets>=12.0,<16.0" aiohttp openpyxl playwright playwright-stealth -i https://mirrors.aliyun.com/pypi/simple/
Write-Host "  Done"

# Step 2: Playwright browsers
Write-Host "[2/4] Installing Playwright browsers..."
$pw = Join-Path $VENV_DIR "Scripts\playwright.exe"
if (Test-Path $pw) { & $pw install chromium 2>$null }
Write-Host "  Done"

# Step 3: Clean
Write-Host "[3/4] Cleaning old build..."
$buildDir = Join-Path $LUFFY_DIR "build"
$distExe = Join-Path $LUFFY_DIR "dist\luffy-agent.exe"
if (Test-Path $buildDir) { Remove-Item -Recurse -Force $buildDir }
if (Test-Path $distExe) { Remove-Item -Force $distExe }

# Step 4: PyInstaller
Write-Host "[4/4] Building luffy-agent.exe ..."
Set-Location $LUFFY_DIR

$pyiArgs = @(
    "-m", "PyInstaller",
    "--onefile", "--name", "luffy-agent", "--console", "--noconfirm", "--clean",
    "--hidden-import", "playwright",
    "--hidden-import", "playwright.async_api",
    "--hidden-import", "websockets",
    "--hidden-import", "aiohttp",
    "--hidden-import", "openpyxl",
    "--hidden-import", "playwright_stealth",
    "--hidden-import", "config",
    "--hidden-import", "utils",
    "--hidden-import", "utils.browser",
    "--hidden-import", "utils.excel",
    "--hidden-import", "utils.image",
    "--hidden-import", "utils.logger",
    "--hidden-import", "login",
    "--hidden-import", "login.taobao_login",
    "--hidden-import", "login.weixin_login",
    "--hidden-import", "login.shipinhao_login",
    "--hidden-import", "login.doudian_login",
    "--hidden-import", "login.qianniu_login",
    "--hidden-import", "login.e3e3_login",
    "--hidden-import", "login.xiaohongshu_login",
    "--hidden-import", "crawler",
    "--hidden-import", "crawler.tmall_crawler",
    "--hidden-import", "uploader",
    "--hidden-import", "uploader.weixin_uploader",
    "--hidden-import", "uploader.shipinhao_uploader",
    "--hidden-import", "uploader.doudian_uploader",
    "--hidden-import", "uploader.xiaohongshu_uploader",
    "--hidden-import", "uploader.qianniu_uploader",
    "--hidden-import", "server.services.crawler_service",
    "--hidden-import", "server.services.uploader_service",
    "--add-data", "config.py;.",
    "--add-data", "utils;utils",
    "--add-data", "login;login",
    "--add-data", "crawler;crawler",
    "--add-data", "uploader;uploader",
    "--add-data", "server\services;server\services",
    "--add-data", "state;state",
    "agent_main.py"
)

& $PYTHON_EXE @pyiArgs

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "[ERR] Build failed"
    Read-Host "Press Enter"
    exit 1
}

$output = Join-Path $LUFFY_DIR "dist\luffy-agent.exe"
if (Test-Path $output) {
    Copy-Item $output (Join-Path $LUFFY_DIR "luffy-agent.exe") -Force
    $size = (Get-Item $output).Length
    Write-Host ""
    Write-Host "============================================"
    Write-Host "  Build OK!"
    Write-Host "  Output: $(Join-Path $LUFFY_DIR 'luffy-agent.exe')"
    Write-Host "  Size: $([math]::Round($size / 1MB, 1)) MB"
    Write-Host "============================================"
} else {
    Write-Host "[ERR] Output file not found"
}

Write-Host ""
Read-Host "Press Enter to exit"
