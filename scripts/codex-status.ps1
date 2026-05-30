param(
    [string]$BaseUrl = "https://jvlangai.com",
    [switch]$SkipGitHub,
    [switch]$CheckEcs,
    [string]$RemoteHost = "root@47.118.16.115",
    [string]$RemoteKey = "C:/Users/Administrator/.ssh/ZS.pem",
    [int]$RemotePort = 8001
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Write-Section {
    param([string]$Title)
    Write-Host ""
    Write-Host "== $Title =="
}

function Try-JsonRequest {
    param([string]$Url)
    try {
        return Invoke-RestMethod -Uri $Url -TimeoutSec 8
    }
    catch {
        return $null
    }
}

function Get-GhJson {
    param([string[]]$GhArgs)
    try {
        $raw = & gh @GhArgs 2>$null
        if (-not $raw) { return $null }
        return $raw | ConvertFrom-Json
    }
    catch {
        return $null
    }
}

Write-Host "[codex] Collaboration status"

Write-Section "Git"
$branch = git branch --show-current 2>$null
if ([string]::IsNullOrWhiteSpace($branch)) {
    $branch = "detached"
}
$head = git rev-parse --short HEAD 2>$null
$originMain = git rev-parse --short origin/main 2>$null
Write-Host "Branch: $branch"
Write-Host "HEAD: $head"
Write-Host "origin/main: $originMain"

$status = git status --short
if ($status) {
    Write-Host "Working tree changes:"
    $status | ForEach-Object { Write-Host "  $_" }
}
else {
    Write-Host "Working tree: clean"
}

$worktrees = git worktree list 2>$null
if ($worktrees) {
    Write-Host "Worktrees:"
    $worktrees | ForEach-Object { Write-Host "  $_" }
}

if (-not $SkipGitHub) {
    Write-Section "GitHub PRs"
    $prs = Get-GhJson @("pr", "list", "--state", "open", "--json", "number,title,headRefName,baseRefName,mergeStateStatus,isDraft", "--limit", "20")
    if ($prs -and $prs.Count -gt 0) {
        foreach ($pr in $prs) {
            $draft = if ($pr.isDraft) { " draft" } else { "" }
            Write-Host ("#{0} [{1}->{2}] {3} ({4}{5})" -f $pr.number, $pr.headRefName, $pr.baseRefName, $pr.title, $pr.mergeStateStatus, $draft)
        }
    }
    else {
        Write-Host "No open PRs or gh unavailable"
    }

    Write-Section "Codex Lanes"
    $lanes = Get-GhJson @("issue", "list", "--state", "open", "--label", "codex:lane", "--json", "number,title,labels,assignees", "--limit", "20")
    if ($lanes -and $lanes.Count -gt 0) {
        foreach ($lane in $lanes) {
            $labels = @($lane.labels | ForEach-Object { $_.name }) -join ","
            Write-Host ("#{0} {1} [{2}]" -f $lane.number, $lane.title, $labels)
        }
    }
    else {
        Write-Host "No Codex lane issues or gh unavailable"
    }

    Write-Section "Active Codex Issues"
    $issues = Get-GhJson @("issue", "list", "--state", "open", "--label", "codex:active", "--json", "number,title,labels,assignees", "--limit", "50")
    $activeTaskCount = 0
    if ($issues -and $issues.Count -gt 0) {
        foreach ($issue in $issues) {
            $labelNames = @($issue.labels | ForEach-Object { $_.name })
            if ($labelNames -contains "codex:lane") {
                continue
            }
            $labels = $labelNames -join ","
            Write-Host ("#{0} {1} [{2}]" -f $issue.number, $issue.title, $labels)
            $activeTaskCount += 1
        }
    }
    if ($activeTaskCount -eq 0) {
        Write-Host "No active Codex issues or gh unavailable"
    }

    Write-Section "Locks"
    $lockIssues = Get-GhJson @("issue", "list", "--state", "open", "--json", "number,title,labels", "--limit", "100")
    $lockCount = 0
    if ($lockIssues -and $lockIssues.Count -gt 0) {
        foreach ($issue in $lockIssues) {
            $locks = @($issue.labels | Where-Object { $_.name -like "lock:*" } | ForEach-Object { $_.name }) -join ","
            if ($locks) {
                Write-Host ("#{0} {1} [{2}]" -f $issue.number, $issue.title, $locks)
                $lockCount += 1
            }
        }
    }
    if ($lockCount -eq 0) {
        Write-Host "No open lock issues or gh unavailable"
    }

    Write-Section "Deploy Gate"
    $blocked = Get-GhJson @("issue", "list", "--state", "open", "--label", "deploy:blocked", "--json", "number,title", "--limit", "20")
    if ($blocked -and $blocked.Count -gt 0) {
        Write-Host "deploy: blocked"
        foreach ($issue in $blocked) {
            Write-Host ("  #{0} {1}" -f $issue.number, $issue.title)
        }
    }
    else {
        Write-Host "deploy: no deploy:blocked issues found"
    }
}

Write-Section "Public Health"
$health = Try-JsonRequest "$BaseUrl/api/health"
if ($health) {
    Write-Host ("api/health: ok service={0} agents={1}" -f $health.service, $health.agents)
}
else {
    Write-Host "api/health: unavailable"
}

$jvlangHealth = Try-JsonRequest "$BaseUrl/api/jvlang/health"
if ($jvlangHealth) {
    Write-Host ("api/jvlang/health: ok db={0} agents={1}" -f $jvlangHealth.db, $jvlangHealth.agents)
}
else {
    Write-Host "api/jvlang/health: unavailable"
}

if ($CheckEcs) {
    Write-Section "ECS Readonly Check"
    try {
        $remoteCmd = "curl -s http://127.0.0.1:$RemotePort/api/health && echo && curl -s http://127.0.0.1:$RemotePort/api/jvlang/health"
        ssh -i $RemoteKey $RemoteHost $remoteCmd
    }
    catch {
        Write-Host "ECS readonly check failed: $($_.Exception.Message)"
    }
}
