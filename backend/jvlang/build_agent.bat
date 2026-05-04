@echo off
chcp 65001 >nul 2>&1
setlocal

set "JVLANG_DIR=%~dp0"
set "VENV_DIR=%JVLANG_DIR%.venv"
set "PYTHON_EXE=%VENV_DIR%\Scripts\python.exe"
set "PIP_EXE=%VENV_DIR%\Scripts\pip.exe"
set "SYS_PYTHON=C:\Users\郭雷A\.local\bin\python3.11.exe"

echo ============================================
echo   Jvlang Agent Build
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
if exist "%JVLANG_DIR%build" rd /s /q "%JVLANG_DIR%build"
if exist "%JVLANG_DIR%dist\jvlang-agent.exe" del /q "%JVLANG_DIR%dist\jvlang-agent.exe"

echo [4/4] Building jvlang-agent.exe ...
cd /d "%JVLANG_DIR%"

"%PYTHON_EXE%" -m PyInstaller --onefile --name jvlang-agent --console --noconfirm --clean --hidden-import playwright --hidden-import playwright.async_api --hidden-import websockets --hidden-import aiohttp --hidden-import openpyxl --hidden-import config --hidden-import utils --hidden-import utils.browser --hidden-import utils.excel --hidden-import utils.image --hidden-import utils.logger --hidden-import login --hidden-import login.taobao_login --hidden-import login.weixin_login --hidden-import login.shipinhao_login --hidden-import login.doudian_login --hidden-import login.qianniu_login --hidden-import login.e3e3_login --hidden-import login.xiaohongshu_login --hidden-import login.xhs_note_login --hidden-import crawler --hidden-import crawler.tmall_crawler --hidden-import uploader --hidden-import uploader.weixin_uploader --hidden-import uploader.shipinhao_uploader --hidden-import uploader.doudian_uploader --hidden-import uploader.xiaohongshu_uploader --hidden-import uploader.qianniu_uploader --hidden-import uploader.xhs_note_publisher --hidden-import jvlang.services.crawler_service --hidden-import jvlang.services.uploader_service --hidden-import jvlang.ai.image_utils --add-data "config.py;." --add-data "utils;utils" --add-data "login;login" --add-data "crawler;crawler" --add-data "uploader;uploader" --add-data "services;jvlang\services" --add-data "ai;jvlang\ai" --add-data "state;state" agent_main.py

if errorlevel 1 (
    echo.
    echo [ERR] Build failed
    pause
    exit /b 1
)

if exist "%JVLANG_DIR%dist\jvlang-agent.exe" (
    copy /Y "%JVLANG_DIR%dist\jvlang-agent.exe" "%JVLANG_DIR%jvlang-agent.exe" >nul
    echo.
    echo ============================================
    echo   Build OK!
    echo   Output: %JVLANG_DIR%jvlang-agent.exe
    echo ============================================
) else (
    echo [ERR] Output file not found
)

echo.
pause
