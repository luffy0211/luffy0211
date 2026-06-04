param(
    [string]$RemoteHost = "root@47.118.16.115",
    [string]$RemoteKey = "$env:USERPROFILE\.ssh\ZS.pem",
    [string]$RemotePath = "/opt/ecom-image-optimizer",
    [int]$BluePort = 8001,
    [int]$GreenPort = 8002,
    [string]$NginxSite = "/etc/nginx/sites-enabled/ecom",
    [string]$ArchivePath = "$env:TEMP\ecom-deploy.tar.gz",
    [int]$DrainSeconds = 20,
    [switch]$SkipBuild,
    [switch]$SkipBackendDeps,
    [switch]$SkipDbMigration,
    [switch]$SkipGitCheck,
    [switch]$Backup,
    [switch]$Force,
    [switch]$DryRun,
    [switch]$SetupOnly,
    [switch]$Rollback,
    [switch]$StopOldAfterSwitch,
    [switch]$SkipAgentSwitchCheck,
    [switch]$SkipSmoke,
    [switch]$RequireSmoke,
    [switch]$SkipNotify,
    [string]$NotifyWebhookUrl = $env:ECOM_DEPLOY_FEISHU_WEBHOOK_URL,
    [string]$SmokeBaseUrl = "https://jvlangai.com",
    [string]$SmokeUsername = $env:ECOM_SMOKE_USER,
    [string]$SmokePassword = $env:ECOM_SMOKE_PASSWORD,
    [int]$AgentReconnectSeconds = 45,
    [int]$TargetPort = 0
)

$ErrorActionPreference = "Stop"

function Get-ConfiguredEnvironmentValue {
    param([string[]]$Names)

    foreach ($name in $Names) {
        foreach ($scope in @("Process", "User", "Machine")) {
            $value = [Environment]::GetEnvironmentVariable($name, $scope)
            if (-not [string]::IsNullOrWhiteSpace($value)) {
                return $value
            }
        }
    }
    return ""
}

if ([string]::IsNullOrWhiteSpace($NotifyWebhookUrl)) {
    $NotifyWebhookUrl = Get-ConfiguredEnvironmentValue -Names @("ECOM_DEPLOY_FEISHU_WEBHOOK_URL", "FEISHU_WEBHOOK_URL")
}

if ([string]::IsNullOrWhiteSpace($SmokeUsername)) {
    $SmokeUsername = Get-ConfiguredEnvironmentValue -Names @("ECOM_SMOKE_USER")
}

if ([string]::IsNullOrWhiteSpace($SmokePassword)) {
    $resolvedValue = Get-ConfiguredEnvironmentValue -Names @("ECOM_SMOKE_PASSWORD")
    if (-not [string]::IsNullOrWhiteSpace($resolvedValue)) {
        Set-Variable -Name "SmokePassword" -Value $resolvedValue -Scope Script
    }
}

function Invoke-Checked {
    param(
        [string]$FilePath,
        [string[]]$Arguments,
        [string]$Step
    )

    Write-Host "[run] $Step"
    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Step failed with exit code $LASTEXITCODE"
    }
}

function Invoke-Remote {
    param([string]$Command, [string]$Step)
    Invoke-Checked -FilePath "ssh" -Arguments @("-i", $RemoteKey, $RemoteHost, $Command) -Step $Step
}

function Invoke-RemoteBash {
    param([string]$Script, [string]$Step)
    $payload = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($Script -replace "`r", "")))
    Invoke-Remote -Command "printf '%s' '$payload' | base64 -d | bash" -Step $Step
}

function Invoke-RemotePython {
    param([string]$Script, [string]$Step)
    $payload = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($Script -replace "`r", "")))
    Invoke-Remote -Command "printf '%s' '$payload' | base64 -d | python3 -" -Step $Step
}

function Test-SmokeCredentialsPresent {
    return (-not [string]::IsNullOrWhiteSpace($SmokeUsername) -and -not [string]::IsNullOrWhiteSpace($SmokePassword))
}

function Assert-SmokePreflight {
    if ($SkipSmoke -and $RequireSmoke) {
        throw "-SkipSmoke and -RequireSmoke cannot be used together."
    }

    if ($RequireSmoke -and -not (Test-SmokeCredentialsPresent)) {
        throw "production smoke credentials missing: set ECOM_SMOKE_USER and ECOM_SMOKE_PASSWORD"
    }
}

function Invoke-PostDeploySmoke {
    if ($SkipSmoke) {
        Write-Host "[info] production smoke skipped by -SkipSmoke"
        return "skipped-by-flag"
    }

    if (-not (Test-SmokeCredentialsPresent)) {
        Write-Host "[warn] production smoke credentials missing: set ECOM_SMOKE_USER and ECOM_SMOKE_PASSWORD; smoke skipped"
        return "skipped-missing-credentials"
    }

    $previousUser = $env:ECOM_SMOKE_USER
    $previousPassword = $env:ECOM_SMOKE_PASSWORD
    try {
        $env:ECOM_SMOKE_USER = $SmokeUsername
        $env:ECOM_SMOKE_PASSWORD = $SmokePassword
        Invoke-Checked -FilePath "powershell" -Arguments @(
            "-ExecutionPolicy", "Bypass",
            "-File", ".\scripts\smoke-prod.ps1",
            "-BaseUrl", $SmokeBaseUrl
        ) -Step "production smoke"
        return "passed"
    }
    finally {
        if ($null -eq $previousUser) {
            Remove-Item Env:\ECOM_SMOKE_USER -ErrorAction SilentlyContinue
        }
        else {
            $env:ECOM_SMOKE_USER = $previousUser
        }

        if ($null -eq $previousPassword) {
            Remove-Item Env:\ECOM_SMOKE_PASSWORD -ErrorAction SilentlyContinue
        }
        else {
            $env:ECOM_SMOKE_PASSWORD = $previousPassword
        }
    }
}

function Get-DeployCommit {
    try {
        return (git rev-parse --short HEAD).Trim()
    }
    catch {
        return "unknown"
    }
}

function Convert-NotificationText {
    param([string]$EscapedJsonString)
    return ($EscapedJsonString | ConvertFrom-Json)
}

function ConvertTo-Utf8RequestBody {
    param([string]$Text)
    return ,([System.Text.Encoding]::UTF8.GetBytes($Text))
}

function Get-DeployNotificationStatusLabel {
    param([string]$Status)
    $labels = @{
        "success" = Convert-NotificationText '"\u6210\u529f"'
        "rollback" = Convert-NotificationText '"\u5df2\u56de\u6eda"'
    }
    if ($labels.ContainsKey($Status)) {
        return $labels[$Status]
    }
    return $Status
}

function Get-SmokeStatusLabel {
    param([string]$Status)
    $labels = @{
        "passed" = Convert-NotificationText '"\u901a\u8fc7"'
        "skipped-by-flag" = Convert-NotificationText '"\u5df2\u8df3\u8fc7\uff08\u624b\u52a8\u53c2\u6570\uff09"'
        "skipped-missing-credentials" = Convert-NotificationText '"\u5df2\u8df3\u8fc7\uff08\u7f3a\u5c11\u5192\u70df\u8d26\u53f7\uff09"'
        "not-run" = Convert-NotificationText '"\u672a\u8fd0\u884c"'
    }
    if ($labels.ContainsKey($Status)) {
        return $labels[$Status]
    }
    return $Status
}

function Send-DeployNotification {
    param(
        [string]$Status,
        [string]$Title,
        [string[]]$Lines = @()
    )

    if ($SkipNotify) {
        Write-Host "[info] deploy notification skipped by -SkipNotify"
        return
    }

    if ([string]::IsNullOrWhiteSpace($NotifyWebhookUrl)) {
        Write-Host "[info] deploy notification skipped: no webhook configured"
        return
    }

    $statusLabel = Get-DeployNotificationStatusLabel -Status $Status
    $baseLines = @(
        $Title,
        "$(Convert-NotificationText '"\u72b6\u6001\uff1a"')$statusLabel",
        "$(Convert-NotificationText '"\u4e3b\u673a\uff1a"')$RemoteHost",
        "$(Convert-NotificationText '"\u63d0\u4ea4\uff1a"')$(Get-DeployCommit)",
        "$(Convert-NotificationText '"\u65f6\u95f4\uff1a"')$([DateTimeOffset]::Now.ToString('yyyy-MM-dd HH:mm:ss zzz'))"
    )
    $text = (($baseLines + $Lines) -join "`n")
    $payload = @{
        msg_type = "text"
        content = @{
            text = $text
        }
    } | ConvertTo-Json -Depth 5

    try {
        $payloadBody = ConvertTo-Utf8RequestBody -Text $payload
        $response = Invoke-RestMethod -Uri $NotifyWebhookUrl -Method Post -ContentType "application/json; charset=utf-8" -Body $payloadBody -TimeoutSec 10
        $properties = if ($null -eq $response) { @() } else { @($response.PSObject.Properties.Name) }
        if ($properties -contains "code" -and [int]$response.code -ne 0) {
            throw "webhook returned code=$($response.code)"
        }
        if ($properties -contains "StatusCode" -and [int]$response.StatusCode -ne 0) {
            throw "webhook returned StatusCode=$($response.StatusCode)"
        }
        Write-Host "[ok] deploy notification sent: $Status"
    }
    catch {
        Write-Host "[warn] deploy notification failed: $($_.Exception.Message)"
    }
}

function Assert-CleanMain {
    git fetch origin main | Out-Host
    $head = (git rev-parse HEAD).Trim()
    $origin = (git rev-parse origin/main).Trim()
    if ($head -ne $origin) {
        throw "Refusing to deploy: HEAD ($head) is not origin/main ($origin). Merge to main first."
    }

    $changes = git status --porcelain
    if ($changes) {
        Write-Host "[fail] working tree is not clean:"
        $changes | ForEach-Object { Write-Host "  $_" }
        throw "Refusing to deploy with uncommitted changes."
    }
}

function New-DeployArchive {
    if (Test-Path $ArchivePath) {
        Remove-Item -LiteralPath $ArchivePath -Force
    }

    $excludes = @(
        ".git", ".claude", ".codex", ".githooks", ".pytest_cache", ".ruff_cache", ".superpowers",
        ".venv", "venv", "node_modules", ".next", "dist", "build", "__pycache__",
        "*.pyc", "*.py[cod]", "*.egg-info", "*.exe", "outputs", "uploads", "data", "logs", "state", "archive",
        "backend/jvlang/debug",
        "*.db", "*.db-journal", "*.db-wal", "*.db-shm", ".env", ".env.*", "*/.env", "*/.env.*",
        ".secret_key", "*/.secret_key", ".jvlang_token.json", "*/.jvlang_token.json",
        ".playwright-mcp", ".vscode", ".idea", "*.tar.gz", "*.zip", "*.log"
    )

    $args = @("-czf", $ArchivePath)
    foreach ($exclude in $excludes) {
        $args += "--exclude=$exclude"
    }
    $args += "."

    Invoke-Checked -FilePath "tar" -Arguments $args -Step "create deploy archive"

    $matches = tar -tzf $ArchivePath | Select-String -Pattern '(^|/)\.env($|\.)|\.env\.local|\.db($|-journal$|-wal$|-shm$)|(^|/)\.secret_key$|(^|/)\.jvlang_token\.json$|node_modules|\.git/|\.next/|backend/jvlang/state|backend/jvlang/debug'
    if ($matches) {
        Write-Host "[fail] archive contains protected paths:"
        $matches | ForEach-Object { Write-Host "  $($_.Line)" }
        throw "Deploy archive failed protected-path check."
    }

    $item = Get-Item $ArchivePath
    Write-Host ("[ok] archive {0} ({1:N2} MB)" -f $item.FullName, ($item.Length / 1MB))
}

function Get-RemoteActivePort {
    $script = @"
import pathlib
import re

text = pathlib.Path("$NginxSite").read_text()
match = re.search(r"upstream\s+jvlang_backend\s*\{.*?server\s+127\.0\.0\.1:(\d+);", text, re.S)
print(match.group(1) if match else "")
"@
    $payload = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($script -replace "`r", "")))
    $output = & ssh -i $RemoteKey $RemoteHost "printf '%s' '$payload' | base64 -d | python3 -"
    $port = ($output | Select-Object -Last 1).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $port) {
        throw "Unable to determine active nginx backend port."
    }
    return [int]$port
}

function Get-OtherPort {
    param([int]$Port)
    if ($Port -eq $BluePort) { return $GreenPort }
    if ($Port -eq $GreenPort) { return $BluePort }
    throw "Active port $Port is not one of expected ports: $BluePort, $GreenPort"
}

function Get-ServiceNameForPort {
    param([int]$Port)
    if ($Port -eq $BluePort) { return "ecom-backend-blue" }
    if ($Port -eq $GreenPort) { return "ecom-backend-green" }
    throw "Unknown backend port: $Port"
}

function Install-RemoteBlueGreenUnits {
    $script = @'
set -euo pipefail
remote_path="__REMOTE_PATH__"
env_file="/etc/ecom-image-optimizer/.env"
write_unit() {
  local service_name="$1"
  local port="$2"
  cat >"/etc/systemd/system/${service_name}.service" <<UNIT
[Unit]
Description=Ecom Image Optimizer Backend ${service_name} (FastAPI)
After=network.target

[Service]
Type=simple
User=ecom
Group=ecom
WorkingDirectory=${remote_path}/backend
EnvironmentFile=${env_file}
ExecStartPre=+/usr/bin/chown -R ecom:ecom ${remote_path}/backend/
ExecStart=${remote_path}/backend/.venv/bin/uvicorn main:app --host 127.0.0.1 --port ${port} --workers 1 --proxy-headers --forwarded-allow-ips=127.0.0.1
Restart=always
RestartSec=3
StandardOutput=journal
StandardError=journal
MemoryMax=1200M
TasksMax=256

[Install]
WantedBy=multi-user.target
UNIT
}
write_unit ecom-backend-blue __BLUE_PORT__
write_unit ecom-backend-green __GREEN_PORT__
systemctl daemon-reload
echo "units: ok"
'@
    $script = $script.Replace("__REMOTE_PATH__", $RemotePath).Replace("__BLUE_PORT__", "$BluePort").Replace("__GREEN_PORT__", "$GreenPort")
    Invoke-RemoteBash -Script $script -Step "install blue-green systemd units"
}

function Assert-NoRunningTasks {
    if ($Force) {
        Write-Host "[info] -Force set; running task guard is bypassed."
        return
    }

    $script = @"
import json
import pathlib
import sqlite3
import sys

db = pathlib.Path("$RemotePath/backend/data.db")
if not db.exists():
    print(json.dumps({"ok": False, "error": f"missing db: {db}"}))
    sys.exit(2)

active_statuses = ("running", "crawling", "scoring", "fetching")
tables = (
    "tasks",
    "selection_tasks",
    "batch_image_tasks",
    "seedance_tasks",
    "ai_image_tasks",
)
summary = {}
with sqlite3.connect(str(db)) as conn:
    for table in tables:
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (table,),
        ).fetchone()
        if not exists:
            continue
        columns = [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]
        if "status" not in columns:
            continue
        placeholders = ",".join("?" for _ in active_statuses)
        count = conn.execute(
            f"SELECT COUNT(*) FROM {table} WHERE status IN ({placeholders})",
            active_statuses,
        ).fetchone()[0]
        summary[table] = count

active_total = sum(summary.values())
print(json.dumps({"ok": active_total == 0, "active_total": active_total, "tables": summary}, ensure_ascii=True))
sys.exit(1 if active_total else 0)
"@

    Write-Host "[run] running task guard"
    $payload = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($script -replace "`r", "")))
    & ssh -i $RemoteKey $RemoteHost "cd $RemotePath && printf '%s' '$payload' | base64 -d | backend/.venv/bin/python -"
    if ($LASTEXITCODE -ne 0) {
        throw "Refusing blue-green deploy because active tasks exist. Re-run with -Force only after manual confirmation."
    }
}

function Test-RemoteBackend {
    param([int]$Port, [string]$Label)
    Invoke-Remote -Command "curl -fsS http://127.0.0.1:$Port/api/health && echo && curl -fsS http://127.0.0.1:$Port/api/jvlang/health && echo && curl -fsS http://127.0.0.1:$Port/api/jvlang/agent/version" -Step "$Label health check"
}

function Get-RemoteAgentCount {
    param([int]$Port)
    $raw = & ssh -i $RemoteKey $RemoteHost "curl -fsS http://127.0.0.1:$Port/api/health"
    if ($LASTEXITCODE -ne 0 -or -not $raw) {
        throw "Unable to read agent count from backend port $Port."
    }
    $health = $raw | ConvertFrom-Json
    if ($null -eq $health.agents) {
        return 0
    }
    return [int]$health.agents
}

function Get-AgentVersionNotificationLines {
    param([int]$Port)

    try {
        $raw = & ssh -i $RemoteKey $RemoteHost "curl -fsS http://127.0.0.1:$Port/api/jvlang/agent/version" 2>$null
        if (-not $raw) {
            return @("$(Convert-NotificationText '"\u7248\u672c\u4fe1\u606f\uff1a"')$(Convert-NotificationText '"\u8bfb\u53d6\u5931\u8d25"')")
        }

        $versionInfo = ($raw -join "`n") | ConvertFrom-Json
        $exeVersion = if ([string]::IsNullOrWhiteSpace($versionInfo.version)) { "unknown" } else { [string]$versionInfo.version }
        $moduleVersion = if ([string]::IsNullOrWhiteSpace($versionInfo.module_version)) { "none" } else { [string]$versionInfo.module_version }
        $minExeVersion = if ([string]::IsNullOrWhiteSpace($versionInfo.min_exe_version)) { "unknown" } else { [string]$versionInfo.min_exe_version }

        return @(
            "$(Convert-NotificationText '"\u0045\u0058\u0045\u7248\u672c\uff1a"')$exeVersion",
            "$(Convert-NotificationText '"\u70ed\u66f4\u65b0\u6a21\u5757\uff1a"')$moduleVersion",
            "$(Convert-NotificationText '"\u6700\u4f4e\u0045\u0058\u0045\uff1a"')$minExeVersion"
        )
    }
    catch {
        return @("$(Convert-NotificationText '"\u7248\u672c\u4fe1\u606f\uff1a"')$(Convert-NotificationText '"\u8bfb\u53d6\u5931\u8d25"')")
    }
}

function Wait-AgentsAfterSwitch {
    param(
        [int]$Port,
        [int]$ExpectedAgents
    )

    if ($SkipAgentSwitchCheck -or $ExpectedAgents -le 0) {
        Write-Host "[info] agent switch check skipped; expected agents: $ExpectedAgents"
        return
    }

    $deadline = (Get-Date).AddSeconds($AgentReconnectSeconds)
    do {
        $count = Get-RemoteAgentCount -Port $Port
        if ($count -ge $ExpectedAgents) {
            Write-Host "[ok] agents on port $Port recovered: $count/$ExpectedAgents"
            return
        }
        Write-Host "[info] waiting for agents on port ${Port}: $count/$ExpectedAgents"
        Start-Sleep -Seconds 5
    } while ((Get-Date) -lt $deadline)

    throw "Agents did not recover on port $Port within $AgentReconnectSeconds seconds."
}

function Switch-NginxPort {
    param([int]$Port)
    $script = @"
import pathlib
import re
import shutil
import subprocess
import time

path = pathlib.Path("$NginxSite")
text = path.read_text()
backup_dir = pathlib.Path("/etc/nginx/bluegreen-backups")
backup_dir.mkdir(parents=True, exist_ok=True)
backup = backup_dir / (path.name + ".bluegreen-" + time.strftime("%Y%m%d-%H%M%S"))
shutil.copy2(path, backup)

def replace_upstream(body, name):
    pattern = r"(upstream\s+" + re.escape(name) + r"\s*\{.*?server\s+127\.0\.0\.1:)(\d+)(;)"
    new_body, count = re.subn(pattern, r"\g<1>$Port\3", body, count=1, flags=re.S)
    if count != 1:
        raise SystemExit(f"failed to update upstream {name}")
    return new_body

text = replace_upstream(text, "ecom_backend")
text = replace_upstream(text, "jvlang_backend")
path.write_text(text)
subprocess.check_call(["nginx", "-t"])
subprocess.check_call(["systemctl", "reload", "nginx"])
print(f"nginx: switched to $Port; backup={backup}")
"@
    Invoke-RemotePython -Script $script -Step "switch nginx to port $Port"
}

function Stop-PortServices {
    param([int]$Port)
    $service = Get-ServiceNameForPort -Port $Port
    $legacy = if ($Port -eq $BluePort) { "ecom-backend" } else { "" }
    $cmd = "systemctl stop $service 2>/dev/null || true; systemctl disable $service 2>/dev/null || true"
    if ($legacy) {
        $cmd += "; systemctl stop $legacy 2>/dev/null || true; systemctl disable $legacy 2>/dev/null || true"
    }
    Invoke-Remote -Command $cmd -Step "stop old backend services on port $Port"
}

function Start-PortService {
    param([int]$Port)
    $service = Get-ServiceNameForPort -Port $Port
    Invoke-Remote -Command "systemctl enable $service >/dev/null && systemctl restart $service && sleep 4 && systemctl is-active $service" -Step "start $service"
}

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path $RemoteKey)) {
    throw "Remote key missing: $RemoteKey"
}

if ($SetupOnly -and $Rollback) {
    throw "-SetupOnly and -Rollback cannot be used together."
}

if ($SetupOnly) {
    Install-RemoteBlueGreenUnits
    Write-Host "[ok] setup complete; no code upload or traffic switch was performed."
    exit 0
}

$activePort = Get-RemoteActivePort
$deployPort = if ($TargetPort -ne 0) { $TargetPort } elseif ($Rollback) { Get-OtherPort -Port $activePort } else { Get-OtherPort -Port $activePort }

if ($deployPort -ne $BluePort -and $deployPort -ne $GreenPort) {
    throw "Target port must be $BluePort or $GreenPort."
}
if ($deployPort -eq $activePort) {
    throw "Target port $deployPort is already active."
}

Write-Host "[info] active port: $activePort"
Write-Host "[info] target port: $deployPort"

if ($Rollback) {
    if ($DryRun) {
        Write-Host "[ok] dry run complete; rollback would start target port $deployPort, verify health, and switch nginx."
        exit 0
    }
    Start-PortService -Port $deployPort
    Test-RemoteBackend -Port $deployPort -Label "rollback target"
    Switch-NginxPort -Port $deployPort
    Write-Host "[ok] rollback switched nginx to $deployPort"
    exit 0
}

Assert-SmokePreflight
Assert-NoRunningTasks

if (-not $SkipGitCheck) {
    Assert-CleanMain
}

Invoke-Checked -FilePath "powershell" -Arguments @("-ExecutionPolicy", "Bypass", "-File", ".\scripts\check-secrets.ps1", "-All") -Step "secret check"

if (-not $SkipBuild) {
    Push-Location frontend
    try {
        Invoke-Checked -FilePath "npm" -Arguments @("run", "build") -Step "frontend build"
    }
    finally {
        Pop-Location
    }
}

New-DeployArchive

if ($DryRun) {
    Write-Host "[ok] dry run complete; archive was not uploaded and traffic was not switched."
    exit 0
}

Install-RemoteBlueGreenUnits
Stop-PortServices -Port $deployPort
Invoke-Checked -FilePath "scp" -Arguments @("-i", $RemoteKey, $ArchivePath, "${RemoteHost}:/tmp/ecom-deploy.tar.gz") -Step "upload archive"

if ($Backup) {
    $backupCmd = "ts=`$(date +%Y%m%d-%H%M%S); tar -czf /tmp/ecom-backup-`$ts.tar.gz -C $RemotePath --exclude='./backend/data.db' --exclude='./backend/*.db' --exclude='./backend/*.db-*' --exclude='./backend/.venv' --exclude='./backend/jvlang/.venv' --exclude='./frontend/node_modules' --exclude='./frontend/.next' --exclude='./backend/uploads' --exclude='./backend/outputs' --exclude='./backend/logs' --exclude='./backend/jvlang/state' --exclude='./.git' . && ls -lh /tmp/ecom-backup-`$ts.tar.gz"
    Invoke-Remote -Command $backupCmd -Step "remote backup"
}

Invoke-Remote -Command "cd $RemotePath && tar -xzf /tmp/ecom-deploy.tar.gz --overwrite && chown -R ecom:ecom $RemotePath && rm /tmp/ecom-deploy.tar.gz" -Step "remote extract"

if (-not $SkipBackendDeps) {
    Invoke-Remote -Command "cd $RemotePath/backend && runuser -u ecom -- .venv/bin/pip install -q -r requirements.prod.txt 2>&1 | tail -5" -Step "backend dependencies"
}

if (-not $SkipDbMigration) {
    $migrationPython = @"
import asyncio
from jvlang.database import Base, engine
async def main():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("db: ok")
asyncio.run(main())
"@
    $migrationPayload = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($migrationPython -replace "`r", "")))
    $migration = "cd $RemotePath/backend && printf '%s' '$migrationPayload' | base64 -d | runuser -u ecom -- .venv/bin/python -"
    Invoke-Remote -Command $migration -Step "database metadata sync"
}

Start-PortService -Port $deployPort
Test-RemoteBackend -Port $deployPort -Label "new backend"
$expectedAgents = Get-RemoteAgentCount -Port $activePort
Write-Host "[info] agents on active port $activePort before switch: $expectedAgents"
Switch-NginxPort -Port $deployPort
Invoke-Remote -Command "curl -fsS https://jvlangai.com/api/health && echo && curl -fsS https://jvlangai.com/api/jvlang/health" -Step "public health check"
try {
    if (-not $SkipAgentSwitchCheck -and $expectedAgents -gt 0) {
        Write-Host "[run] stopping old backend on port $activePort to force Agent websocket reconnect"
        Stop-PortServices -Port $activePort
    }
    Wait-AgentsAfterSwitch -Port $deployPort -ExpectedAgents $expectedAgents
}
catch {
    $agentSwitchError = $_.Exception.Message
    Write-Host "[fail] $agentSwitchError"
    Write-Host "[run] starting old backend on port $activePort for rollback"
    Start-PortService -Port $activePort
    Test-RemoteBackend -Port $activePort -Label "rollback backend"
    Write-Host "[run] rolling nginx back to port $activePort"
    Switch-NginxPort -Port $activePort
    Invoke-Remote -Command "curl -fsS https://jvlangai.com/api/health && echo && curl -fsS https://jvlangai.com/api/jvlang/health" -Step "rollback public health check"
    Stop-PortServices -Port $deployPort
    $rollbackLines = @(
        (Convert-NotificationText '"\u539f\u56e0\uff1a\u0041\u0067\u0065\u006e\u0074\u0020\u672a\u6062\u590d\u8fde\u63a5"'),
        "$(Convert-NotificationText '"\u9519\u8bef\uff1a"')$agentSwitchError",
        "$(Convert-NotificationText '"\u7aef\u53e3\uff1a"')$activePort <- $deployPort",
        "$(Convert-NotificationText '"\u9884\u671f\u0020\u0041\u0067\u0065\u006e\u0074\u0020\u6570\uff1a"')$expectedAgents"
    ) + (Get-AgentVersionNotificationLines -Port $activePort)
    Send-DeployNotification -Status "rollback" -Title (Convert-NotificationText '"\u004a\u0076\u006c\u0061\u006e\u0067\u0020\u84dd\u7eff\u53d1\u5e03\u5df2\u56de\u6eda"') -Lines $rollbackLines
    throw "Blue-green deploy rolled back because agents did not reconnect to the new backend."
}

$smokeStatus = "not-run"
try {
    $smokeStatus = Invoke-PostDeploySmoke
}
catch {
    $smokeError = $_.Exception.Message
    Write-Host "[fail] production smoke failed: $smokeError"
    Write-Host "[run] starting old backend on port $activePort for rollback"
    Start-PortService -Port $activePort
    Test-RemoteBackend -Port $activePort -Label "rollback backend"
    Write-Host "[run] rolling nginx back to port $activePort"
    Switch-NginxPort -Port $activePort
    Stop-PortServices -Port $deployPort
    if (-not $SkipAgentSwitchCheck -and $expectedAgents -gt 0) {
        Wait-AgentsAfterSwitch -Port $activePort -ExpectedAgents $expectedAgents
    }
    $rollbackLines = @(
        (Convert-NotificationText '"\u539f\u56e0\uff1a\u751f\u4ea7\u5192\u70df\u5931\u8d25"'),
        "$(Convert-NotificationText '"\u9519\u8bef\uff1a"')$smokeError",
        "$(Convert-NotificationText '"\u7aef\u53e3\uff1a"')$activePort <- $deployPort",
        "$(Convert-NotificationText '"\u9884\u671f\u0020\u0041\u0067\u0065\u006e\u0074\u0020\u6570\uff1a"')$expectedAgents"
    ) + (Get-AgentVersionNotificationLines -Port $activePort)
    Send-DeployNotification -Status "rollback" -Title (Convert-NotificationText '"\u004a\u0076\u006c\u0061\u006e\u0067\u0020\u84dd\u7eff\u53d1\u5e03\u5df2\u56de\u6eda"') -Lines $rollbackLines
    throw "Blue-green deploy rolled back because production smoke failed: $smokeError"
}

if ($DrainSeconds -gt 0) {
    Write-Host "[info] draining old backend for $DrainSeconds seconds"
    Start-Sleep -Seconds $DrainSeconds
}

if ($StopOldAfterSwitch -and ($SkipAgentSwitchCheck -or $expectedAgents -le 0)) {
    Stop-PortServices -Port $activePort
}
elseif (-not $SkipAgentSwitchCheck -and $expectedAgents -gt 0) {
    Write-Host "[info] old backend on port $activePort was stopped to force Agent reconnect."
}
else {
    Write-Host "[info] old backend on port $activePort was kept running for rollback. Use -StopOldAfterSwitch on future deploys or stop it manually after the rollback window."
}
Invoke-Remote -Command "systemctl --no-pager --type=service --state=running | grep -E 'ecom-backend|nginx' || true; ss -ltnp | grep -E ':$BluePort|:$GreenPort' || true" -Step "post-switch service status"
$successLines = @(
    "$(Convert-NotificationText '"\u7aef\u53e3\uff1a"')$activePort -> $deployPort",
    "$(Convert-NotificationText '"\u9884\u671f\u0020\u0041\u0067\u0065\u006e\u0074\u0020\u6570\uff1a"')$expectedAgents",
    "$(Convert-NotificationText '"\u751f\u4ea7\u5192\u70df\uff1a"')$(Get-SmokeStatusLabel -Status $smokeStatus)"
) + (Get-AgentVersionNotificationLines -Port $deployPort)
Send-DeployNotification -Status "success" -Title (Convert-NotificationText '"\u004a\u0076\u006c\u0061\u006e\u0067\u0020\u84dd\u7eff\u53d1\u5e03\u5b8c\u6210"') -Lines $successLines
Write-Host "[ok] blue-green ECS deploy complete"
