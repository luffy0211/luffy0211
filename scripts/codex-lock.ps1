param(
    [Parameter(Mandatory = $true)]
    [int]$Issue,
    [Parameter(Mandatory = $true)]
    [string[]]$Lock,
    [switch]$DeployAllowed,
    [switch]$DeployBlocked,
    [switch]$NoActive,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$knownLabels = @{
    "codex:active" = "5319e7"
    "codex:done" = "0e8a16"
    "deploy:blocked" = "b60205"
    "deploy:allowed" = "0e8a16"
    "lock:ecs" = "d93f0b"
    "lock:deploy" = "d93f0b"
    "lock:agent-ws" = "d93f0b"
    "lock:frontend" = "1d76db"
    "lock:backend-api" = "1d76db"
}

function Normalize-Lock {
    param([string]$Value)
    $v = $Value.Trim()
    if (-not $v.StartsWith("lock:")) {
        $v = "lock:$v"
    }
    return $v
}

function Ensure-Label {
    param([string]$Name)
    if ($DryRun) {
        Write-Host "[dry-run] ensure label $Name"
        return
    }
    $exists = $false
    try {
        gh label view $Name *> $null
        $exists = $true
    }
    catch {
        $exists = $false
    }
    if (-not $exists) {
        $color = if ($knownLabels.ContainsKey($Name)) { $knownLabels[$Name] } else { "ededed" }
        gh label create $Name --color $color --description "Codex collaboration label" *> $null
    }
}

$locks = @($Lock | ForEach-Object { Normalize-Lock $_ } | Sort-Object -Unique)
$labels = @()
if (-not $NoActive) { $labels += "codex:active" }
$labels += $locks
if ($DeployAllowed) { $labels += "deploy:allowed" }
if ($DeployBlocked) { $labels += "deploy:blocked" }
$labels = @($labels | Sort-Object -Unique)

Write-Host "[codex] Acquire locks for issue #$Issue"
Write-Host "Labels: $($labels -join ', ')"

foreach ($lockLabel in $locks) {
    Ensure-Label $lockLabel
    if ($DryRun) {
        Write-Host "[dry-run] check no other open issue holds $lockLabel"
        continue
    }
    $raw = gh issue list --state open --label $lockLabel --json number,title --limit 50
    $holders = @($raw | ConvertFrom-Json)
    $conflicts = @($holders | Where-Object { [int]$_.number -ne $Issue })
    if ($conflicts.Count -gt 0) {
        Write-Host "[fail] $lockLabel is already held:"
        $conflicts | ForEach-Object { Write-Host ("  #{0} {1}" -f $_.number, $_.title) }
        exit 1
    }
}

foreach ($label in $labels) {
    Ensure-Label $label
}

if ($DryRun) {
    foreach ($label in $labels) {
        Write-Host "[dry-run] gh issue edit $Issue --add-label $label"
    }
    exit 0
}

foreach ($label in $labels) {
    gh issue edit $Issue --add-label $label *> $null
}

Write-Host "[ok] locks applied"
