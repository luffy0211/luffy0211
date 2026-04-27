# 实时监控 ECS 后端日志（PowerShell）
# 用法: .\skills\ecom-deploy\scripts\logs.ps1 [行数]
param([int]$Lines = 80)

$HOST_ADDR = "root@47.118.16.115"
$KEY       = "$HOME\.ssh\ZS.pem"

Write-Host "══════════════════════════════════════════" -ForegroundColor Cyan
Write-Host "  ECS 后端日志监控  →  $HOST_ADDR"         -ForegroundColor Cyan
Write-Host "  Ctrl+C 退出 | 断线自动重连"               -ForegroundColor Cyan
Write-Host "══════════════════════════════════════════" -ForegroundColor Cyan
Write-Host ""

$cmd = "journalctl -u ecom-backend -n $Lines -f --no-pager --output=short-iso 2>/dev/null"

while ($true) {
    try {
        ssh -i $KEY `
            -o StrictHostKeyChecking=no `
            -o ConnectTimeout=8 `
            -o ServerAliveInterval=15 `
            -o ServerAliveCountMax=3 `
            $HOST_ADDR $cmd | ForEach-Object {
                if     ($_ -match "ERROR")                                 { Write-Host $_ -ForegroundColor Red }
                elseif ($_ -match "WARN")                                  { Write-Host $_ -ForegroundColor Yellow }
                elseif ($_ -match "succeeded|生成成功")                    { Write-Host $_ -ForegroundColor Green }
                elseif ($_ -match "failed|失败")                           { Write-Host $_ -ForegroundColor Red }
                elseif ($_ -match "\[agent:T\d+\].*confirm_plan")          { Write-Host $_ -ForegroundColor Green }
                elseif ($_ -match "\[agent:T\d+\].*generate_plans.*成功")  { Write-Host $_ -ForegroundColor Green }
                elseif ($_ -match "\[agent:T\d+\].*LLM 调用|LLM 回复")    { Write-Host $_ -ForegroundColor Cyan }
                elseif ($_ -match "\[agent:T\d+\]")                        { Write-Host $_ -ForegroundColor Blue }
                elseif ($_ -match "\[floor ")                              { Write-Host $_ -ForegroundColor Cyan }
                elseif ($_ -match "\[tts\]|\[storyboard\]|\[compose\]")   { Write-Host $_ -ForegroundColor Magenta }
                else                                                        { Write-Host $_ }
            }
    } catch {}

    Write-Host "`n连接断开，3 秒后重连…" -ForegroundColor Yellow
    Start-Sleep 3
}
