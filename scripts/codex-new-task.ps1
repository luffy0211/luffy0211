param(
    [Parameter(Mandatory = $true)]
    [string]$Name,
    [int]$Issue = 0,
    [string]$WorktreeRoot = "C:/Users/Administrator/Desktop/ecom-worktrees",
    [string]$BranchPrefix = "codex",
    [string]$BaseRef = "origin/main",
    [switch]$NoFetch,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function New-Slug {
    param([string]$Value)
    $slug = $Value.Trim().ToLowerInvariant()
    $slug = $slug -replace '[^a-z0-9._-]+', '-'
    $slug = $slug -replace '^-+', ''
    $slug = $slug -replace '-+$', ''
    if ([string]::IsNullOrWhiteSpace($slug)) {
        throw "Task name cannot be converted to a branch-safe slug"
    }
    return $slug
}

$slug = New-Slug $Name
$branch = "$BranchPrefix/$slug"
$path = Join-Path $WorktreeRoot $slug

Write-Host "[codex] New task worktree"
Write-Host "Task: $Name"
if ($Issue -gt 0) { Write-Host "Issue: #$Issue" }
Write-Host "Branch: $branch"
Write-Host "Path: $path"
Write-Host "Base: $BaseRef"

if (-not $NoFetch) {
    Write-Host "[run] git fetch origin"
    if (-not $DryRun) {
        git fetch origin
    }
}

$existingBranch = git rev-parse --verify --quiet $branch
if ($existingBranch) {
    throw "Branch already exists: $branch"
}

if (Test-Path $path) {
    throw "Worktree path already exists: $path"
}

if ($DryRun) {
    Write-Host "[dry-run] New-Item -ItemType Directory -Force $WorktreeRoot"
    Write-Host "[dry-run] git worktree add -b $branch $path $BaseRef"
    Write-Host "[dry-run] cd $path"
    exit 0
}

New-Item -ItemType Directory -Force -Path $WorktreeRoot | Out-Null
git worktree add -b $branch $path $BaseRef

Write-Host "[ok] worktree created"
Write-Host "cd $path"
