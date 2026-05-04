@echo off
chcp 65001 >nul 2>&1
setlocal

set "LUFFY_DIR=%~dp0"
set "VENV_DIR=%LUFFY_DIR%.venv"
set "PYTHON_EXE=%VENV_DIR%\Scripts\python.exe"
set "PIP_EXE=%VENV_DIR%\Scripts\pip.exe"
set "SYS_PYTHON=C:\Users\郭雷A\.local\bin\python3.11.exe"

echo ============================================
echo   Luffy Agent Build
echo ============================================
echo.

rem Create venv if not exists
if not exist "%PYTHON_EXE%" (
    echo [0/4] Creating .venv ...
    "%SYS_PYTHON%" -m venv "%VENV_DIR%"
    if errorlevel 1 (
        echo [ERR] Failed to create venv
        pause
        exit /b 1
    )
    echo   venv created
)

echo [1/4] Installing dependencies...
"%PIP_EXE%" install -q pyinstaller "websockets>=12.0,<16.0" aiohttp openpyxl playwright -i https://mirrors.aliyun.com/pypi/simple/
echo   Done

echo [2/4] Installing Playwright browsers...
"%VENV_DIR%\Scripts\playwright.exe" install chromium 2>nul
echo   Done

echo [3/4] Cleaning old build...
if exist "%LUFFY_DIR%build" rd /s /q "%LUFFY_DIR%build"
if exist "%LUFFY_DIR%dist\luffy-agent.exe" del /q "%LUFFY_DIR%dist\luffy-agent.exe"

echo [4/4] Building luffy-agent.exe ...
cd /d "%LUFFY_DIR%"

"%PYTHON_EXE%" -m PyInstaller --onefile --name luffy-agent --console --noconfirm --clean --hidden-import playwright --hidden-import playwright.async_api --hidden-import websockets --hidden-import aiohttp --hidden-import openpyxl --hidden-import config --hidden-import utils --hidden-import utils.browser --hidden-import utils.excel --hidden-import utils.image --hidden-import utils.logger --hidden-import login --hidden-import login.taobao_login --hidden-import login.weixin_login --hidden-import login.shipinhao_login --hidden-import login.doudian_login --hidden-import login.qianniu_login --hidden-import login.e3e3_login --hidden-import login.xiaohongshu_login --hidden-import login.xhs_note_login --hidden-import crawler --hidden-import crawler.tmall_crawler --hidden-import uploader --hidden-import uploader.weixin_uploader --hidden-import uploader.shipinhao_uploader --hidden-import uploader.doudian_uploader --hidden-import uploader.xiaohongshu_uploader --hidden-import uploader.qianniu_uploader --hidden-import uploader.xhs_note_publisher --hidden-import luffy.services.crawler_service --hidden-import luffy.services.uploader_service --hidden-import luffy.ai.image_utils --add-data "config.py;." --add-data "utils;utils" --add-data "login;login" --add-data "crawler;crawler" --add-data "uploader;uploader" --add-data "services;luffy\services" --add-data "ai;luffy\ai" --add-data "state;state" agent_main.py

if errorlevel 1 (
    echo.
    echo [ERR] Build failed
    pause
    exit /b 1
)

if exist "%LUFFY_DIR%dist\luffy-agent.exe" (
    copy /Y "%LUFFY_DIR%dist\luffy-agent.exe" "%LUFFY_DIR%luffy-agent.exe" >nul
    echo.
    echo ============================================
    echo   Build OK!
    echo   Output: %LUFFY_DIR%luffy-agent.exe
    echo ============================================
) else (
    echo [ERR] Output file not found
)

echo.
pause
