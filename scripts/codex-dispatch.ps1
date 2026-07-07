param(
    [Parameter(Mandatory = $true)]
    [string[]]$Lane,
    [string]$Message = "",
    [string]$MessageFile = "",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$laneIssues = @{
    "1" = 33
    "frontend" = 33
    "lane-1" = 33
    "2" = 34
    "bugfix" = 34
    "lane-2" = 34
    "3" = 35
    "feature" = 35
    "lane-3" = 35
    "4" = 36
    "planning" = 36
    "lane-4" = 36
    "5" = 37
    "chores" = 37
    "lane-5" = 37
    "6" = 38
    "manager" = 38
    "lane-6" = 38
}

function Resolve-LaneIssue {
    param([string]$Value)
    $key = $Value.Trim().ToLowerInvariant()
    if (-not $laneIssues.ContainsKey($key)) {
        throw "Unknown lane '$Value'. Use 1-6 or frontend, bugfix, feature, planning, chores, manager."
    }
    return [int]$laneIssues[$key]
}

if ($MessageFile) {
    if (-not (Test-Path -LiteralPath $MessageFile)) {
        throw "Message file not found: $MessageFile"
    }
    $Message = Get-Content -LiteralPath $MessageFile -Raw
}

if ([string]::IsNullOrWhiteSpace($Message)) {
    throw "Provide -Message or -MessageFile."
}

$laneValues = @($Lane | ForEach-Object { $_ -split "," } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$issues = @($laneValues | ForEach-Object { Resolve-LaneIssue $_ } | Sort-Object -Unique)
$timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss zzz"
$body = @"
[codex-dispatch] $timestamp

$Message
"@

Write-Host "[codex] Dispatch message"
Write-Host "Issues: $($issues -join ', ')"

foreach ($issue in $issues) {
    if ($DryRun) {
        Write-Host "[dry-run] gh issue comment $issue --body <message>"
        continue
    }
    gh issue comment $issue --body $body | Out-Null
    Write-Host "[ok] posted to issue #$issue"
}
