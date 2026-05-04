@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

set "JVLANG_DIR=%~dp0"

echo ============================================
echo   巨浪 Jvlang Agent 启动器
echo ============================================
echo.

set "PYTHONPATH=%JVLANG_DIR%"
if not defined JVLANG_SERVER_URL set "JVLANG_SERVER_URL=http://localhost:8000"
echo [信息] PYTHONPATH=%JVLANG_DIR%
echo [信息] JVLANG_SERVER_URL=%JVLANG_SERVER_URL%

cd /d "%JVLANG_DIR%"

if not exist "%JVLANG_DIR%jvlang-agent.exe" (
    echo [错误] 未找到 jvlang-agent.exe
    echo 请将 jvlang-agent.exe 放到: %JVLANG_DIR%
    pause
    exit /b 1
)

rem 关闭已有的 Agent 进程
taskkill /f /im "jvlang-agent.exe" >nul 2>&1
taskkill /f /im "jvlang-agent (2).exe" >nul 2>&1
ping -n 3 127.0.0.1 >nul

rem 清理旧的 _MEI 临时目录
for /d %%d in ("%TEMP%\_MEI*") do rd /s /q "%%d" >nul 2>&1

echo [信息] 正在启动 jvlang-agent.exe ...
start "JvlangAgent" "%JVLANG_DIR%jvlang-agent.exe"

rem 等待 _MEI 目录出现（最多等 20 秒）
echo [信息] 等待 Agent 初始化...
set "MEI_DIR="
for /L %%i in (1,1,20) do (
    if not defined MEI_DIR (
        ping -n 2 127.0.0.1 >nul
        for /f "delims=" %%d in ('dir /b /ad /o-d "%TEMP%\_MEI*" 2^>nul') do (
            if not defined MEI_DIR set "MEI_DIR=%TEMP%\%%d"
        )
    )
)

if not defined MEI_DIR (
    echo [警告] 未找到 _MEI 目录，模块注入跳过
    goto :done
)

echo [信息] 注入项目模块到 !MEI_DIR! ...

rem 为 login/crawler/uploader/utils 创建目录软链接
for %%M in (login crawler uploader utils) do (
    if exist "%JVLANG_DIR%%%M" if not exist "!MEI_DIR!\%%M" (
        mklink /J "!MEI_DIR!\%%M" "%JVLANG_DIR%%%M" >nul 2>&1
        if errorlevel 1 (
            xcopy /E /I /Y /Q "%JVLANG_DIR%%%M" "!MEI_DIR!\%%M" >nul 2>&1
        )
        echo   %%M  已注入
    )
)

rem 复制单文件
for %%F in (config.py txt1.py) do (
    if exist "%JVLANG_DIR%%%F" if not exist "!MEI_DIR!\%%F" (
        copy /Y "%JVLANG_DIR%%%F" "!MEI_DIR!\%%F" >nul 2>&1
        echo   %%F  已注入
    )
)

echo [信息] 模块注入完成

:done
echo.
echo ============================================
echo   Agent 已启动！请查看弹出的控制台窗口。
echo ============================================
echo.
pause
