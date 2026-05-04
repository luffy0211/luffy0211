@echo off
chcp 65001 >nul 2>&1
setlocal

set "JVLANG_DIR=%~dp0"
set "EXE_FILE=%JVLANG_DIR%jvlang-agent.exe"
set "PEM_FILE=C:\Users\郭雷A\Desktop\ZS.pem"
set "REMOTE_HOST=root@47.118.16.115"
set "REMOTE_DIR=/opt/ecom-image-optimizer/downloads"

echo ============================================
echo   上传 jvlang-agent.exe 到服务器
echo ============================================
echo.

if not exist "%EXE_FILE%" (
    echo [错误] 未找到 jvlang-agent.exe，请先运行 build_agent.bat
    pause
    exit /b 1
)

for %%F in ("%EXE_FILE%") do echo   本地文件: %%~fF  (%%~zF bytes)

echo.
echo [1/2] 在服务器上创建 downloads 目录...
ssh -i "%PEM_FILE%" -o StrictHostKeyChecking=no %REMOTE_HOST% "mkdir -p %REMOTE_DIR% && chown ecom:ecom %REMOTE_DIR%"

echo [2/2] 上传 jvlang-agent.exe（约 60MB，请耐心等待）...
scp -i "%PEM_FILE%" -o StrictHostKeyChecking=no "%EXE_FILE%" %REMOTE_HOST%:%REMOTE_DIR%/jvlang-agent.exe

if errorlevel 1 (
    echo [错误] 上传失败
    pause
    exit /b 1
)

echo.
echo ============================================
echo   上传完成！
echo   下载地址: https://jvlangai.com/downloads/jvlang-agent.exe
echo ============================================
echo.
pause
