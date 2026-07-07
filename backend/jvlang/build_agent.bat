@echo off
chcp 65001 >nul 2>&1
setlocal

set "JVLANG_DIR=%~dp0"
set "VENV_DIR=%JVLANG_DIR%.venv"
set "PYTHON_EXE=%VENV_DIR%\Scripts\python.exe"
set "PIP_EXE=%VENV_DIR%\Scripts\pip.exe"
rem 自动检测系统 Python 路径
for /f "delims=" %%p in ('where python 2^>nul') do set "SYS_PYTHON=%%p" & goto :python_found
echo [ERR] Python not found in PATH
pause
exit /b 1
:python_found

echo ============================================
echo   Jvlang Agent Build (onefile)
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
"%PIP_EXE%" install -q pyinstaller "websockets>=12.0,<16.0" aiohttp openpyxl requests beautifulsoup4 lxml Pillow "playwright==1.45.0" "cloakbrowser==0.3.27" "camoufox==0.4.11" -i https://mirrors.aliyun.com/pypi/simple/
echo   Done

echo [2/4] Installing Playwright browsers...
"%VENV_DIR%\Scripts\playwright.exe" install chromium 2>nul
echo   Done

echo [3/4] Reading EXE_VERSION and cleaning old build...
set "VERSION_FILE=%JVLANG_DIR%..\..\EXE_VERSION"
if not exist "%VERSION_FILE%" (
    echo [ERR] EXE_VERSION file not found: %VERSION_FILE%
    pause
    exit /b 1
)
set /p CURRENT_VERSION=<"%VERSION_FILE%"
echo   Version: %CURRENT_VERSION%

if exist "%JVLANG_DIR%build" rd /s /q "%JVLANG_DIR%build"
if exist "%JVLANG_DIR%dist\jvlang-agent" rd /s /q "%JVLANG_DIR%dist\jvlang-agent"
if exist "%JVLANG_DIR%dist\jvlang-agent.exe" del /q "%JVLANG_DIR%dist\jvlang-agent.exe"

echo [4/4] Building jvlang-agent (onefile) via spec ...
cd /d "%JVLANG_DIR%"

"%PYTHON_EXE%" -m PyInstaller --noconfirm --clean jvlang-agent.spec

if errorlevel 1 (
    echo.
    echo [ERR] Build failed
    pause
    exit /b 1
)

if not exist "%JVLANG_DIR%dist\jvlang-agent.exe" (
    echo [ERR] Output not found: dist\jvlang-agent.exe
    pause
    exit /b 1
)

echo [5/5] Smoke test...
"%JVLANG_DIR%dist\jvlang-agent.exe" --check
if errorlevel 1 (
    echo [ERR] Smoke test FAILED
    pause
    exit /b 1
)

echo.
echo ============================================
echo   Build OK! Version: %CURRENT_VERSION%
echo   EXE   : dist\jvlang-agent.exe
echo   Next  : cd ..\.. ^&^& python upload_agent.py
echo ============================================

echo.
pause
