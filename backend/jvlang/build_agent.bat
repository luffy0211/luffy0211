@echo off
chcp 65001 >nul 2>&1
setlocal

set "JVLANG_DIR=%~dp0"
set "VENV_DIR=%JVLANG_DIR%.venv"
set "PYTHON_EXE=%VENV_DIR%\Scripts\python.exe"
set "PIP_EXE=%VENV_DIR%\Scripts\pip.exe"
set "SYS_PYTHON=C:\Users\Administrator\AppData\Local\Programs\Python\Python311\python.exe"

echo ============================================
echo   Jvlang Agent Build (v1.1.0 onedir)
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
"%PIP_EXE%" install -q pyinstaller "websockets>=12.0,<16.0" aiohttp openpyxl requests beautifulsoup4 lxml "playwright==1.45.0" -i https://mirrors.aliyun.com/pypi/simple/
echo   Done

echo [2/4] Installing Playwright browsers...
"%VENV_DIR%\Scripts\playwright.exe" install chromium 2>nul
echo   Done

echo [3/4] Reading VERSION and cleaning old build...
rem VERSION 唯一真相源：backend/jvlang/VERSION
rem 不再 powershell replace agent_main.py —— 运行时由 _read_version_at_startup() 读文件
set "VERSION_FILE=%JVLANG_DIR%VERSION"
if not exist "%VERSION_FILE%" (
    echo [ERR] VERSION file not found: %VERSION_FILE%
    pause
    exit /b 1
)
set /p CURRENT_VERSION=<"%VERSION_FILE%"
echo   Version: %CURRENT_VERSION%

if exist "%JVLANG_DIR%build" rd /s /q "%JVLANG_DIR%build"
if exist "%JVLANG_DIR%dist\jvlang-agent" rd /s /q "%JVLANG_DIR%dist\jvlang-agent"
if exist "%JVLANG_DIR%dist\jvlang-agent.exe" del /q "%JVLANG_DIR%dist\jvlang-agent.exe"
if exist "%JVLANG_DIR%dist\jvlang-agent-v%CURRENT_VERSION%.zip" del /q "%JVLANG_DIR%dist\jvlang-agent-v%CURRENT_VERSION%.zip"

echo [4/4] Building jvlang-agent (onedir) via spec ...
cd /d "%JVLANG_DIR%"

"%PYTHON_EXE%" -m PyInstaller --noconfirm --clean jvlang-agent.spec

if errorlevel 1 (
    echo.
    echo [ERR] Build failed
    pause
    exit /b 1
)

if not exist "%JVLANG_DIR%dist\jvlang-agent\jvlang-agent.exe" (
    echo [ERR] Output not found: dist\jvlang-agent\jvlang-agent.exe
    pause
    exit /b 1
)

echo [5/5] Creating update zip...
rem v1.1.0 onedir：打 zip 供客户端自动更新下载
set "ZIP_OUT=%JVLANG_DIR%dist\jvlang-agent-v%CURRENT_VERSION%.zip"
powershell -NoProfile -Command "Compress-Archive -Path '%JVLANG_DIR%dist\jvlang-agent\*' -DestinationPath '%ZIP_OUT%' -Force"
if not exist "%ZIP_OUT%" (
    echo [ERR] Zip not created
    pause
    exit /b 1
)

rem 复制主 exe 到惯用位置（老脚本期望 jvlang-agent.exe 和根 dist）
copy /Y "%JVLANG_DIR%dist\jvlang-agent\jvlang-agent.exe" "%JVLANG_DIR%jvlang-agent.exe" >nul 2>&1
if not exist "%JVLANG_DIR%..\..\dist" mkdir "%JVLANG_DIR%..\..\dist" >nul 2>&1
copy /Y "%ZIP_OUT%" "%JVLANG_DIR%..\..\dist\" >nul 2>&1

echo.
echo ============================================
echo   Build OK! Version: %CURRENT_VERSION%
echo   EXE   : dist\jvlang-agent\jvlang-agent.exe
echo   Zip   : %ZIP_OUT%
echo   Deploy: upload zip, bump %VERSION_FILE%, server /agent/version returns zip URL
echo ============================================

echo.
pause
