param(
    [Parameter(Mandatory = $true)]
    [string[]]$Lane,
    [string]$Message = "",
    [string]$MessageFile = "",
    [ValidateSet("ReadOnly", "Edit", "Full")]
    [string]$Mode = "ReadOnly",
    [string]$RunRoot = "C:/Users/Administrator/Desktop/ecom-codex-runs",
    [switch]$Foreground,
    [switch]$DryRun,
    [switch]$UseCodexSandbox
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

$lanes = @{
    "1" = @{
        Name = "Lane 1 Frontend"
        Path = "C:/Users/Administrator/Desktop/ecom-worktrees/lane-1-frontend"
        Issue = 33
        Scope = "frontend UI, UX, browser verification, frontend API client"
    }
    "frontend" = @{
        Name = "Lane 1 Frontend"
        Path = "C:/Users/Administrator/Desktop/ecom-worktrees/lane-1-frontend"
        Issue = 33
        Scope = "frontend UI, UX, browser verification, frontend API client"
    }
    "2" = @{
        Name = "Lane 2 Bugfix"
        Path = "C:/Users/Administrator/Desktop/ecom-worktrees/lane-2-bugfix"
        Issue = 34
        Scope = "bug diagnosis, regression fixes, low-risk repair"
    }
    "bugfix" = @{
        Name = "Lane 2 Bugfix"
        Path = "C:/Users/Administrator/Desktop/ecom-worktrees/lane-2-bugfix"
        Issue = 34
        Scope = "bug diagnosis, regression fixes, low-risk repair"
    }
    "3" = @{
        Name = "Lane 3 Feature"
        Path = "C:/Users/Administrator/Desktop/ecom-worktrees/lane-3-feature"
        Issue = 35
        Scope = "new feature design and implementation"
    }
    "feature" = @{
        Name = "Lane 3 Feature"
        Path = "C:/Users/Administrator/Desktop/ecom-worktrees/lane-3-feature"
        Issue = 35
        Scope = "new feature design and implementation"
    }
    "4" = @{
        Name = "Lane 4 Planning"
        Path = "C:/Users/Administrator/Desktop/ecom-worktrees/lane-4-planning"
        Issue = 36
        Scope = "planning, product direction, acceptance criteria"
    }
    "planning" = @{
        Name = "Lane 4 Planning"
        Path = "C:/Users/Administrator/Desktop/ecom-worktrees/lane-4-planning"
        Issue = 36
        Scope = "planning, product direction, acceptance criteria"
    }
    "5" = @{
        Name = "Lane 5 Chores"
        Path = "C:/Users/Administrator/Desktop/ecom-worktrees/lane-5-chores"
        Issue = 37
        Scope = "scripts, tests, CI, documentation, coordination tooling"
    }
    "chores" = @{
        Name = "Lane 5 Chores"
        Path = "C:/Users/Administrator/Desktop/ecom-worktrees/lane-5-chores"
        Issue = 37
        Scope = "scripts, tests, CI, documentation, coordination tooling"
    }
    "6" = @{
        Name = "Lane 6 Manager"
        Path = "C:/Users/Administrator/Desktop/ecom-worktrees/lane-6-manager"
        Issue = 38
        Scope = "coordination, merge ordering, release gate"
    }
    "manager" = @{
        Name = "Lane 6 Manager"
        Path = "C:/Users/Administrator/Desktop/ecom-worktrees/lane-6-manager"
        Issue = 38
        Scope = "coordination, merge ordering, release gate"
    }
}

function Resolve-Lane {
    param([string]$Value)
    $key = $Value.Trim().ToLowerInvariant()
    if (-not $lanes.ContainsKey($key)) {
        throw "Unknown lane '$Value'. Use 1-6 or frontend, bugfix, feature, planning, chores, manager."
    }
    return $lanes[$key]
}

function Get-Sandbox {
    param(
        [string]$Value,
        [bool]$UseNativeSandbox
    )

    if (-not $UseNativeSandbox) {
        return "danger-full-access"
    }

    if ($Value -eq "ReadOnly") { return "read-only" }
    if ($Value -eq "Edit") { return "workspace-write" }
    return "danger-full-access"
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
$seenIssues = @{}
$targets = @()
foreach ($laneValue in $laneValues) {
    $resolved = Resolve-Lane $laneValue
    $issueKey = [string]$resolved.Issue
    if (-not $seenIssues.ContainsKey($issueKey)) {
        $seenIssues[$issueKey] = $true
        $targets += $resolved
    }
}
if ($targets.Count -eq 0) {
    throw "No valid lanes selected."
}

New-Item -ItemType Directory -Force -Path $RunRoot | Out-Null
$sandbox = Get-Sandbox -Value $Mode -UseNativeSandbox ([bool]$UseCodexSandbox)
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"

foreach ($target in $targets) {
    $laneName = $target.Name
    $worktree = $target.Path
    $issue = $target.Issue
    $scope = $target.Scope

    if (-not (Test-Path -LiteralPath $worktree)) {
        throw "Worktree not found for $laneName`: $worktree"
    }

    $slug = ($laneName.ToLowerInvariant() -replace '[^a-z0-9]+', '-').Trim("-")
    $runId = "$timestamp-$slug"
    $runDir = Join-Path $RunRoot $runId
    $promptPath = Join-Path $runDir "prompt.md"
    $scriptPath = Join-Path $runDir "run.ps1"
    $jsonLog = Join-Path $runDir "events.jsonl"
    $textLog = Join-Path $runDir "console.log"
    $finalPath = Join-Path $runDir "final.md"
    $exitPath = Join-Path $runDir "exit.txt"
    $pidPath = Join-Path $runDir "pid.txt"
    $metaPath = Join-Path $runDir "meta.json"

    Write-Host "[codex-worker] $laneName"
    Write-Host "Run: $runId"
    Write-Host "Mode: $Mode"
    Write-Host "CodexSandbox: $sandbox"
    Write-Host "Worktree: $worktree"
    Write-Host "RunDir: $runDir"

    if ($DryRun) {
        Write-Host "[dry-run] would create run files under $runDir"
        Write-Host "[dry-run] powershell -ExecutionPolicy Bypass -File $scriptPath"
        continue
    }

    New-Item -ItemType Directory -Force -Path $runDir | Out-Null

    $prompt = @"
You are $laneName for the Jvlang e-commerce project.

Worktree:
$worktree

Lane issue:
#$issue

Owned scope:
$scope

Execution mode:
$Mode

Codex process sandbox:
$sandbox

Note:
- Execution mode is the lane's behavioral contract.
- By default this Windows runner starts Codex with danger-full-access because read-only/workspace-write can fail in hidden background workers with CreateProcessWithLogonW 1326/1909.
- If this mode is ReadOnly, the lane must still only inspect and report.

Non-negotiable rules:
- Do not deploy ECS.
- Do not restart backend services.
- Do not change Nginx, systemd, Agent WebSocket, agent_registry, agent_main, or blue-green deploy logic unless the user explicitly asked for it in this task.
- Do not edit .env, frontend/.env.local, *.db, backend/jvlang/state/*.json, token files, or secret files.
- Do not push directly to main.
- Do not revert unrelated user or other-Codex changes.
- Start by checking git status and project instructions.
- If this mode is ReadOnly, do not edit files.
- If code changes are needed but the mode is ReadOnly, report the exact recommended edit scope instead of editing.
- Keep the final report concise and include verification run or why it was not run.

Task:
$Message
"@
    Set-Content -LiteralPath $promptPath -Value $prompt -Encoding UTF8

    $script = @"
`$ErrorActionPreference = "Continue"
Set-Location '$worktree'
`$env:CODEX_DISABLE_UPDATE_CHECK = "1"
`$started = Get-Date -Format o
"started=`$started" | Set-Content -LiteralPath '$exitPath' -Encoding UTF8
try {
    Get-Content -LiteralPath '$promptPath' -Raw |
        codex --ask-for-approval never exec --cd '$worktree' --sandbox '$sandbox' --output-last-message '$finalPath' --json - *> '$jsonLog'
    `$code = `$LASTEXITCODE
    "exit=`$code`nfinished=`$(Get-Date -Format o)" | Set-Content -LiteralPath '$exitPath' -Encoding UTF8
    exit `$code
}
catch {
    "exit=999`nfinished=`$(Get-Date -Format o)`nerror=`$(`$_.Exception.Message)" | Set-Content -LiteralPath '$exitPath' -Encoding UTF8
    throw
}
"@
    Set-Content -LiteralPath $scriptPath -Value $script -Encoding UTF8

    $meta = [ordered]@{
        runId = $runId
        lane = $laneName
        issue = $issue
        mode = $Mode
        sandbox = $sandbox
        foreground = [bool]$Foreground
        worktree = $worktree
        runDir = $runDir
        prompt = $promptPath
        log = $jsonLog
        final = $finalPath
        exit = $exitPath
        createdAt = (Get-Date -Format o)
    }
    $meta | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $metaPath -Encoding UTF8

    $windowStyle = if ($Foreground) { "Normal" } else { "Hidden" }
    $process = Start-Process -FilePath powershell -ArgumentList @("-ExecutionPolicy", "Bypass", "-File", $scriptPath) -WindowStyle $windowStyle -PassThru
    Set-Content -LiteralPath $pidPath -Value $process.Id -Encoding UTF8
    Write-Host "[ok] started pid=$($process.Id)"
}
