@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

set LUFFY_SERVER_URL=http://localhost:8000

echo ============================================
echo   Luffy Agent - localhost:8000
echo ============================================

set "LUFFY_DIR=D:\zsh\backend\luffy\"
set "EXE=D:\zsh\dist\luffy-agent.exe"

if not exist "%EXE%" (
    echo [错误] 未找到 luffy-agent.exe
    pause
    exit /b 1
)

rem 关闭已有进程
taskkill /f /im "luffy-agent.exe" >nul 2>&1
ping -n 2 127.0.0.1 >nul

rem 清理旧 _MEI 目录
for /d %%d in ("%TEMP%\_MEI*") do rd /s /q "%%d" >nul 2>&1

echo [信息] 启动代理...
start "" "%EXE%"

rem 等待 _MEI 目录出现（最多等 20 秒）
echo [信息] 等待代理初始化...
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

echo [信息] 注入模块到 !MEI_DIR! ...
rem ai/ anti_detect/ 是笔记发布用的（rpc_publish_note 依赖）
for %%M in (login crawler uploader utils ai anti_detect) do (
    if exist "%LUFFY_DIR%%%M" if not exist "!MEI_DIR!\%%M" (
        mklink /J "!MEI_DIR!\%%M" "%LUFFY_DIR%%%M" >nul 2>&1
        if errorlevel 1 (
            xcopy /E /I /Y /Q "%LUFFY_DIR%%%M" "!MEI_DIR!\%%M" >nul 2>&1
        )
        echo   %%M  已注入
    )
)
for %%F in (config.py txt1.py) do (
    if exist "%LUFFY_DIR%%%F" if not exist "!MEI_DIR!\%%F" (
        copy /Y "%LUFFY_DIR%%%F" "!MEI_DIR!\%%F" >nul 2>&1
        echo   %%F  已注入
    )
)

:done
echo [信息] 模块注入完成
pause
