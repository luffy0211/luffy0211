param(
    [Parameter(Mandatory = $true)]
    [string]$RunId,
    [string]$RunRoot = "C:/Users/Administrator/Desktop/ecom-codex-runs"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $RunRoot)) {
    throw "No run root found: $RunRoot"
}

$matches = @(Get-ChildItem -LiteralPath $RunRoot -Directory | Where-Object { $_.Name -like "*$RunId*" })
if ($matches.Count -eq 0) {
    throw "No run matched '$RunId'"
}
if ($matches.Count -gt 1) {
    Write-Host "Multiple runs matched '$RunId':"
    $matches | ForEach-Object { Write-Host "  $($_.Name)" }
    throw "Use a more specific RunId."
}

$runDir = $matches[0].FullName
$pidPath = Join-Path $runDir "pid.txt"
$exitPath = Join-Path $runDir "exit.txt"

if (-not (Test-Path -LiteralPath $pidPath)) {
    throw "Run has no pid file: $runDir"
}

$pidValue = (Get-Content -LiteralPath $pidPath -Raw).Trim()
if (-not $pidValue) {
    throw "Run pid file is empty: $pidPath"
}

$proc = Get-Process -Id ([int]$pidValue) -ErrorAction SilentlyContinue
if (-not $proc) {
    Write-Host "Process is not running: $pidValue"
    exit 0
}

Write-Host "Stopping run $($matches[0].Name) pid=$pidValue"
Stop-Process -Id ([int]$pidValue) -Force
"exit=stopped`nfinished=$(Get-Date -Format o)" | Set-Content -LiteralPath $exitPath -Encoding UTF8
Write-Host "[ok] stopped"
