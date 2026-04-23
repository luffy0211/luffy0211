# 启动所有服务的脚本

# 设置工作目录
$projectRoot = "C:\Users\Administrator\Desktop\ecom-image-optimizer"
Set-Location $projectRoot

# 加载环境变量
Get-Content .env | ForEach-Object {
    if ($_ -match '^([^#][^=]+)=(.*)$') {
        $name = $matches[1].Trim()
        $value = $matches[2].Trim()
        [Environment]::SetEnvironmentVariable($name, $value, "Process")
        Write-Host "Set $name"
    }
}

Write-Host "`n=== Starting Backend (port 8001) ==="
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$projectRoot\backend'; python -m uvicorn main:app --host 0.0.0.0 --port 8001 --reload" -WindowStyle Minimized

Start-Sleep -Seconds 5

Write-Host "`n=== Starting Proxy Server (port 8000) ==="
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$projectRoot'; python proxy_server.py" -WindowStyle Minimized

Start-Sleep -Seconds 3

Write-Host "`n=== All services started ==="
Write-Host "Backend API: http://localhost:8001"
Write-Host "Proxy Server: http://localhost:8000"
Write-Host "Public URL: https://4ebc0109.r12.cpolar.top"
Write-Host "`nPress any key to exit..."
$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
