param(
    [string]$BaseUrl = "http://localhost:8000"
)

$ErrorActionPreference = "Stop"

function Write-Section {
    param([string]$Title)
    Write-Host ""
    Write-Host "== $Title =="
}

function Get-Json {
    param([string]$Url)
    try {
        return Invoke-RestMethod -Uri $Url -TimeoutSec 5
    }
    catch {
        return $null
    }
}

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "[ecom] Project: ecom-image-optimizer"

Write-Section "Git"
try {
    $branch = git branch --show-current 2>$null
    if ([string]::IsNullOrWhiteSpace($branch)) {
        $head = git rev-parse --short HEAD 2>$null
        Write-Host "Branch: detached HEAD ($head)"
    }
    else {
        Write-Host "Branch: $branch"
    }
    $changes = git status --short
    if ($changes) {
        Write-Host "Working tree changes:"
        $changes | ForEach-Object { Write-Host "  $_" }
    }
    else {
        Write-Host "Working tree: clean"
    }
}
catch {
    Write-Host "Git status unavailable"
}

Write-Section "Frontend"
if (Test-Path "frontend/out") {
    Write-Host "frontend/out exists"
}
else {
    Write-Host "frontend/out missing; run: cd frontend && npm run build"
}

Write-Section "Backend"
$health = Get-Json "$BaseUrl/api/health"
if ($health) {
    $service = if ($health.service) { $health.service } else { "unknown" }
    $uptime = if ($health.uptime_seconds) { [math]::Round($health.uptime_seconds / 60) } else { $null }
    if ($uptime -ne $null) {
        Write-Host "Backend running: $service, uptime ${uptime}min"
    }
    else {
        Write-Host "Backend running: $service"
    }
    if ($health.agents -ne $null) {
        Write-Host "Agents from health: $($health.agents)"
    }
}
else {
    Write-Host "Backend not reachable at $BaseUrl"
}

$jvlang = Get-Json "$BaseUrl/api/jvlang/health"
if ($jvlang) {
    Write-Host "Jvlang health: OK"
}
else {
    Write-Host "Jvlang health: unavailable"
}

Write-Section "Agent"
$agentVersion = Get-Json "$BaseUrl/api/jvlang/agent/version"
if ($agentVersion) {
    Write-Host "Agent version: $($agentVersion.version)"
    if ($agentVersion.module_version) {
        Write-Host "Module version: $($agentVersion.module_version)"
    }
}
else {
    Write-Host "Agent version unavailable"
}

Write-Section "Database"
$db = "backend/data.db"
if (Test-Path $db) {
    $item = Get-Item $db
    Write-Host ("{0}: {1:N2} MB" -f $db, ($item.Length / 1MB))
}
else {
    Write-Host "$db missing"
}

$legacyDb = "backend/jvlang/data.db"
if (Test-Path $legacyDb) {
    $item = Get-Item $legacyDb
    Write-Host ("{0}: {1:N2} MB (legacy path)" -f $legacyDb, ($item.Length / 1MB))
}
