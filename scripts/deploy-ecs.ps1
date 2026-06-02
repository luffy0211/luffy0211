param(
    [string]$RemoteHost = "root@47.118.16.115",
    [string]$RemoteKey = "$env:USERPROFILE\.ssh\ZS.pem",
    [string]$RemotePath = "/opt/ecom-image-optimizer",
    [int]$RemotePort = 8001,
    [string]$ArchivePath = "$env:TEMP\ecom-deploy.tar.gz",
    [switch]$SkipBuild,
    [switch]$SkipBackendDeps,
    [switch]$SkipDbMigration,
    [switch]$NoRestart,
    [switch]$Backup,
    [switch]$DryRun,
    [switch]$SkipGitCheck
)

$ErrorActionPreference = "Stop"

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

    $matches = tar -tzf $ArchivePath | Select-String -Pattern '(^|/)\.env($|\.)|\.env\.local|\.db($|-journal$|-wal$|-shm$)|(^|/)\.secret_key$|(^|/)\.jvlang_token\.json$|node_modules|\.git/|\.next/|codex_.*\.log|backend/jvlang/state|backend/jvlang/debug'
    if ($matches) {
        Write-Host "[fail] archive contains protected paths:"
        $matches | ForEach-Object { Write-Host "  $($_.Line)" }
        throw "Deploy archive failed protected-path check."
    }

    $item = Get-Item $ArchivePath
    Write-Host ("[ok] archive {0} ({1:N2} MB)" -f $item.FullName, ($item.Length / 1MB))
}

function Invoke-Remote {
    param([string]$Command, [string]$Step)
    Invoke-Checked -FilePath "ssh" -Arguments @("-i", $RemoteKey, $RemoteHost, $Command) -Step $Step
}

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not $SkipGitCheck) {
    Assert-CleanMain
}

if (-not (Test-Path $RemoteKey)) {
    throw "Remote key missing: $RemoteKey"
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
    Write-Host "[ok] dry run complete; archive was not uploaded."
    exit 0
}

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
    print(chr(100)+chr(98)+chr(58)+chr(32)+chr(111)+chr(107))
asyncio.run(main())
"@
    $migrationPayload = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($migrationPython -replace "`r", "")))
    $migration = "cd $RemotePath/backend && printf '%s' '$migrationPayload' | base64 -d | runuser -u ecom -- .venv/bin/python -"
    Invoke-Remote -Command $migration -Step "database metadata sync"
}

if (-not $NoRestart) {
    Invoke-Remote -Command "systemctl restart ecom-backend && sleep 4 && systemctl is-active ecom-backend" -Step "backend restart"
}

Invoke-Checked -FilePath "powershell" -Arguments @("-ExecutionPolicy", "Bypass", "-File", ".\scripts\verify-deploy.ps1", "-RemoteHost", $RemoteHost, "-RemoteKey", $RemoteKey, "-RemotePort", "$RemotePort") -Step "deploy verification"

Write-Host "[ok] ECS deploy complete"
