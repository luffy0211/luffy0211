param(
    [switch]$All
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$protectedPatterns = @(
    '(^|/)\.env($|\.)',
    '\.db$',
    '^backend/jvlang/state/',
    '(^|/)\.secret_key$',
    '(^|/)\.jvlang_token\.json$'
)

$secretPattern = '(api[_-]?key|secret[_-]?key|api[_-]?secret|password|token)\s*[:=]\s*["'']?[^"'']{12,}'

if ($All) {
    $nameOnlyArgs = @("diff", "--name-only", "HEAD")
    $diffArgs = @("diff", "HEAD", "--diff-filter=d")
}
else {
    $nameOnlyArgs = @("diff", "--cached", "--name-only")
    $diffArgs = @("diff", "--cached", "--diff-filter=d")
}

$files = & git @nameOnlyArgs
$blockedFiles = @()
foreach ($file in $files) {
    $normalized = $file -replace '\\', '/'
    foreach ($pattern in $protectedPatterns) {
        if ($normalized -match $pattern) {
            $blockedFiles += $file
            break
        }
    }
}

if ($blockedFiles.Count -gt 0) {
    Write-Host "[fail] protected files are included:"
    $blockedFiles | Sort-Object -Unique | ForEach-Object { Write-Host "  $_" }
    exit 1
}

$diff = & git @diffArgs
$leaks = $diff | Select-String -Pattern $secretPattern -CaseSensitive:$false | Where-Object {
    $_.Line -notmatch 'your_|xxx|example|\.example'
} | Select-Object -First 10

if ($leaks) {
    Write-Host "[fail] possible secret values found in diff:"
    $leaks | ForEach-Object { Write-Host $_.Line }
    exit 1
}

Write-Host "[ok] no protected files or obvious secrets found"
