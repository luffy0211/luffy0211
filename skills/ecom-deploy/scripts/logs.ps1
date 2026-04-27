# ECS backend log monitor (PowerShell)
# Usage: .\skills\ecom-deploy\scripts\logs.ps1 [lines]
param([int]$Lines = 80)

$HOST_ADDR = "root@47.118.16.115"
$KEY       = "$HOME\.ssh\ZS.pem"

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "  ECS Log Monitor -> $HOST_ADDR"           -ForegroundColor Cyan
Write-Host "  Ctrl+C to exit | auto-reconnect"         -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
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
                elseif ($_ -match "succeeded")                             { Write-Host $_ -ForegroundColor Green }
                elseif ($_ -match "failed")                                { Write-Host $_ -ForegroundColor Red }
                elseif ($_ -match "\[agent:T\d+\].*confirm_plan")          { Write-Host $_ -ForegroundColor Green }
                elseif ($_ -match "\[agent:T\d+\].*LLM")                  { Write-Host $_ -ForegroundColor Cyan }
                elseif ($_ -match "\[agent:T\d+\]")                        { Write-Host $_ -ForegroundColor Blue }
                elseif ($_ -match "\[floor ")                              { Write-Host $_ -ForegroundColor Cyan }
                elseif ($_ -match "\[tts\]|\[storyboard\]|\[compose\]")   { Write-Host $_ -ForegroundColor Magenta }
                else                                                        { Write-Host $_ }
            }
    } catch {}

    Write-Host "`nDisconnected (exit $LASTEXITCODE), reconnecting in 3s..." -ForegroundColor Yellow
    Start-Sleep 3
}
