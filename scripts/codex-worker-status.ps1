param(
    [string]$RunRoot = "C:/Users/Administrator/Desktop/ecom-codex-runs",
    [string]$RunId = "",
    [int]$Tail = 0
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

if (-not (Test-Path -LiteralPath $RunRoot)) {
    Write-Host "No run root found: $RunRoot"
    exit 0
}

function Get-RunState {
    param([string]$Dir)

    $metaPath = Join-Path $Dir "meta.json"
    if (-not (Test-Path -LiteralPath $metaPath)) {
        return $null
    }

    $meta = Get-Content -LiteralPath $metaPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $pidPath = Join-Path $Dir "pid.txt"
    $exitPath = Join-Path $Dir "exit.txt"
    $finalPath = Join-Path $Dir "final.md"

    $pidValue = ""
    $alive = $false
    if (Test-Path -LiteralPath $pidPath) {
        $pidValue = (Get-Content -LiteralPath $pidPath -Raw -Encoding UTF8).Trim()
        if ($pidValue) {
            $alive = [bool](Get-Process -Id ([int]$pidValue) -ErrorAction SilentlyContinue)
        }
    }

    $exit = ""
    if (Test-Path -LiteralPath $exitPath) {
        $exit = (Get-Content -LiteralPath $exitPath -Raw -Encoding UTF8).Trim()
    }

    $hasFinal = Test-Path -LiteralPath $finalPath
    $state = if ($alive) { "running" } elseif ($exit -match "exit=0") { "done" } elseif ($exit -match "exit=") { "failed" } else { "created" }

    return [pscustomobject]@{
        RunId = $meta.runId
        Lane = $meta.lane
        Mode = $meta.mode
        State = $state
        Pid = $pidValue
        Final = $hasFinal
        CreatedAt = $meta.createdAt
        RunDir = $Dir
        Log = $meta.log
        FinalPath = $meta.final
        Exit = $exit
    }
}

$dirs = Get-ChildItem -LiteralPath $RunRoot -Directory | Sort-Object Name -Descending
if ($RunId) {
    $dirs = @($dirs | Where-Object { $_.Name -like "*$RunId*" })
}

$runs = @($dirs | ForEach-Object { Get-RunState $_.FullName } | Where-Object { $_ })

if ($runs.Count -eq 0) {
    Write-Host "No runs found."
    exit 0
}

$runs | Select-Object RunId,Lane,Mode,State,Pid,Final,CreatedAt | Format-Table -AutoSize

if ($RunId -or $Tail -gt 0) {
    $selected = $runs | Select-Object -First 1
    Write-Host ""
    Write-Host "Selected: $($selected.RunId)"
    Write-Host "RunDir: $($selected.RunDir)"
    Write-Host "Log: $($selected.Log)"
    Write-Host "Final: $($selected.FinalPath)"
    Write-Host "Exit:"
    Write-Host $selected.Exit

    if ($Tail -gt 0 -and (Test-Path -LiteralPath $selected.Log)) {
        Write-Host ""
        Write-Host "Log tail:"
        Get-Content -LiteralPath $selected.Log -Tail $Tail -Encoding UTF8
    }

    if (Test-Path -LiteralPath $selected.FinalPath) {
        Write-Host ""
        Write-Host "Final:"
        Get-Content -LiteralPath $selected.FinalPath -Raw -Encoding UTF8
    }
}
