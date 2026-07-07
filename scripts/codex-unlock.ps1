param(
    [Parameter(Mandatory = $true)]
    [int]$Issue,
    [string[]]$Lock = @(),
    [switch]$AllLocks,
    [switch]$Done,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Normalize-Lock {
    param([string]$Value)
    $v = $Value.Trim()
    if (-not $v.StartsWith("lock:")) {
        $v = "lock:$v"
    }
    return $v
}

$remove = @()

if ($AllLocks) {
    if ($DryRun) {
        Write-Host "[dry-run] would query issue #$Issue for lock:* labels"
        $remove += "lock:*"
    }
    else {
        $raw = gh issue view $Issue --json labels
        $issue = $raw | ConvertFrom-Json
        $remove += @($issue.labels | Where-Object { $_.name -like "lock:*" } | ForEach-Object { $_.name })
    }
}

if ($Lock.Count -gt 0) {
    $remove += @($Lock | ForEach-Object { Normalize-Lock $_ })
}

if ($Done) {
    $remove += "codex:active"
}

$remove = @($remove | Where-Object { $_ } | Sort-Object -Unique)

if ($remove.Count -eq 0 -and -not $Done) {
    throw "Nothing to unlock. Pass -Lock, -AllLocks, or -Done."
}

Write-Host "[codex] Release labels for issue #$Issue"
if ($remove.Count -gt 0) {
    Write-Host "Remove: $($remove -join ', ')"
}
if ($Done) {
    Write-Host "Add: codex:done"
}

if ($DryRun) {
    foreach ($label in $remove) {
        Write-Host "[dry-run] gh issue edit $Issue --remove-label $label"
    }
    if ($Done) {
        Write-Host "[dry-run] gh issue edit $Issue --add-label codex:done"
    }
    exit 0
}

foreach ($label in $remove) {
    if ($label -ne "lock:*") {
        gh issue edit $Issue --remove-label $label *> $null
    }
}

if ($Done) {
    try {
        gh label view "codex:done" *> $null
    }
    catch {
        gh label create "codex:done" --color "0e8a16" --description "Codex task completed" *> $null
    }
    gh issue edit $Issue --add-label "codex:done" *> $null
}

Write-Host "[ok] labels updated"
