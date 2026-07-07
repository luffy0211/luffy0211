param(
    [string]$BaseUrl = "http://localhost:8000",
    [string]$RemoteHost = "",
    [string]$RemoteKey = "$env:USERPROFILE\.ssh\ZS.pem",
    [int]$RemotePort = 8001
)

$ErrorActionPreference = "Stop"

function Test-Endpoint {
    param(
        [string]$Name,
        [string]$Url
    )

    try {
        $response = Invoke-WebRequest -Uri $Url -TimeoutSec 5 -UseBasicParsing
        if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 300) {
            Write-Host "[ok] $Name $Url"
            return $true
        }
        Write-Host "[fail] $Name $Url status=$($response.StatusCode)"
        return $false
    }
    catch {
        Write-Host "[fail] $Name $Url $($_.Exception.Message)"
        return $false
    }
}

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$ok = $true
$ok = (Test-Endpoint "local health" "$BaseUrl/api/health") -and $ok
$ok = (Test-Endpoint "local jvlang" "$BaseUrl/api/jvlang/health") -and $ok
$ok = (Test-Endpoint "local agent version" "$BaseUrl/api/jvlang/agent/version") -and $ok

if ($RemoteHost) {
    if (-not (Test-Path $RemoteKey)) {
        Write-Host "[fail] remote key missing: $RemoteKey"
        $ok = $false
    }
    else {
        Write-Host "[info] checking remote host $RemoteHost"
        $remoteCmd = "curl -fsS http://127.0.0.1:$RemotePort/api/health && echo && curl -fsS http://127.0.0.1:$RemotePort/api/jvlang/health && echo && curl -fsS http://127.0.0.1:$RemotePort/api/jvlang/agent/version"
        & ssh -i $RemoteKey $RemoteHost $remoteCmd
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[fail] remote health check failed"
            $ok = $false
        }
        else {
            Write-Host "[ok] remote health check passed"
        }
    }
}

if (-not $ok) {
    exit 1
}
