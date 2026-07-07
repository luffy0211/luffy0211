param(
    [string]$BaseUrl = "https://jvlangai.com",
    [string]$Username = $env:ECOM_SMOKE_USER,
    [string]$Password = $env:ECOM_SMOKE_PASSWORD,
    [string]$BrowserPath = $env:ECOM_BROWSER_PATH,
    [int]$TimeoutMs = 30000,
    [int]$SlowMoMs = 0,
    [switch]$Headed
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if ([string]::IsNullOrWhiteSpace($Username)) {
    $Username = Read-Host "Username"
}

if ([string]::IsNullOrWhiteSpace($Password)) {
    $secure = Read-Host "Password" -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try {
        $Password = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    }
    finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
    }
}

$script = Join-Path $PSScriptRoot "smoke_prod_browser.py"
if (-not (Test-Path $script)) {
    Write-Host "[fail] missing script: $script"
    exit 1
}

$oldUser = $env:ECOM_SMOKE_USER
$oldPassword = $env:ECOM_SMOKE_PASSWORD

try {
    $env:ECOM_SMOKE_USER = $Username
    $env:ECOM_SMOKE_PASSWORD = $Password

    $args = @(
        $script,
        "--base-url", $BaseUrl,
        "--username", $Username,
        "--timeout-ms", $TimeoutMs
    )

    if (-not [string]::IsNullOrWhiteSpace($BrowserPath)) {
        $args += @("--browser-path", $BrowserPath)
    }
    if ($SlowMoMs -gt 0) {
        $args += @("--slow-mo-ms", $SlowMoMs)
    }
    if ($Headed) {
        $args += "--headed"
    }

    & python @args
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}
finally {
    $env:ECOM_SMOKE_USER = $oldUser
    $env:ECOM_SMOKE_PASSWORD = $oldPassword
}
