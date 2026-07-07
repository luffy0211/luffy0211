param(
    [string]$Lane = "",
    [int]$Limit = 3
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

function Infer-Lane {
    $branch = git branch --show-current 2>$null
    if ($branch -match "lane-(\d+)") {
        return $Matches[1]
    }

    $leaf = Split-Path -Leaf (Get-Location)
    if ($leaf -match "lane-(\d+)") {
        return $Matches[1]
    }

    throw "Could not infer lane from branch or directory. Pass -Lane 1..6."
}

if ([string]::IsNullOrWhiteSpace($Lane)) {
    $Lane = Infer-Lane
}

if ($Limit -lt 1) {
    throw "-Limit must be 1 or greater."
}

$issue = Resolve-LaneIssue $Lane
$raw = gh issue view $issue --comments --json number,title,url,comments
$view = $raw | ConvertFrom-Json
$comments = @($view.comments | Sort-Object createdAt | Select-Object -Last $Limit)

Write-Host "[codex] Lane inbox"
Write-Host ("Issue: #{0} {1}" -f $view.number, $view.title)
Write-Host ("URL: {0}" -f $view.url)
Write-Host ""

if ($comments.Count -eq 0) {
    Write-Host "No comments found."
    exit 0
}

foreach ($comment in $comments) {
    Write-Host ("--- {0} by {1}" -f $comment.createdAt, $comment.author.login)
    Write-Host $comment.body
    Write-Host ""
}
