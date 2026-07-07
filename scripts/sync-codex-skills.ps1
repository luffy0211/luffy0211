param(
    [string]$CodexSkillsDir = "$env:USERPROFILE\.codex\skills",
    [switch]$NoBackup
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$source = Join-Path $root "skills"

if (-not (Test-Path $source)) {
    throw "Project skills directory not found: $source"
}

if (-not (Test-Path $CodexSkillsDir)) {
    New-Item -ItemType Directory -Force -Path $CodexSkillsDir | Out-Null
}

$resolvedCodexSkillsDir = (Resolve-Path $CodexSkillsDir).Path

$skillNames = @(
    "ecom-debug",
    "ecom-deploy",
    "ecom-status",
    "ecom-tunnel",
    "git-sync",
    "uploader-self-heal"
)

$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backupRoot = Join-Path $CodexSkillsDir ".backup-ecom-$timestamp"

foreach ($name in $skillNames) {
    $src = Join-Path $source $name
    $dst = Join-Path $CodexSkillsDir $name

    if (-not (Test-Path $src)) {
        Write-Host "[skip] missing project skill: $name"
        continue
    }

    $resolvedParent = (Resolve-Path (Split-Path -Parent $dst)).Path
    if ($resolvedParent -ne $resolvedCodexSkillsDir) {
        throw "Refusing to sync outside Codex skills directory: $dst"
    }

    if ((Test-Path $dst) -and (-not $NoBackup)) {
        if (-not (Test-Path $backupRoot)) {
            New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
        }
        Copy-Item -Recurse -Force -Path $dst -Destination (Join-Path $backupRoot $name)
    }

    if (Test-Path $dst) {
        Remove-Item -Recurse -Force -LiteralPath $dst
    }
    Copy-Item -Recurse -Force -Path $src -Destination $dst
    Write-Host "[ok] synced $name"
}

if ((Test-Path $backupRoot) -and (-not $NoBackup)) {
    Write-Host "[info] previous global skills backed up to $backupRoot"
}
