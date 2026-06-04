param(
    [string]$BaseUrl = "https://jvlangai.com",
    [string]$Username = $env:ECOM_SMOKE_USER,
    [string]$Password = $env:ECOM_SMOKE_PASSWORD
)

$ErrorActionPreference = "Stop"

function Get-ConfiguredEnvironmentValue {
    param([string[]]$Names)

    foreach ($name in $Names) {
        foreach ($scope in @("Process", "User", "Machine")) {
            $value = [Environment]::GetEnvironmentVariable($name, $scope)
            if (-not [string]::IsNullOrWhiteSpace($value)) {
                return $value
            }
        }
    }
    return ""
}

if ([string]::IsNullOrWhiteSpace($Username)) {
    $Username = Get-ConfiguredEnvironmentValue -Names @("ECOM_SMOKE_USER")
}

if ([string]::IsNullOrWhiteSpace($Password)) {
    $resolvedValue = Get-ConfiguredEnvironmentValue -Names @("ECOM_SMOKE_PASSWORD")
    if (-not [string]::IsNullOrWhiteSpace($resolvedValue)) {
        Set-Variable -Name "Password" -Value $resolvedValue -Scope Script
    }
}

function Get-ItemCount {
    param($Value)

    if ($null -eq $Value) { return 0 }
    if ($Value -is [array]) { return $Value.Count }
    foreach ($key in @("items", "products", "tasks", "platforms", "data", "results")) {
        if ($Value.PSObject.Properties.Name -contains $key) {
            $nested = $Value.$key
            if ($nested -is [array]) { return $nested.Count }
            if ($null -ne $nested) { return 1 }
            return 0
        }
    }
    return 1
}

function Invoke-Api {
    param(
        [string]$Name,
        [string]$Path,
        [hashtable]$Headers
    )

    try {
        $result = Invoke-RestMethod -Uri "$ApiBase$Path" -Headers $Headers -TimeoutSec 15
        $count = Get-ItemCount $result
        $keys = ($result.PSObject.Properties.Name | Select-Object -First 8) -join ","
        Write-Host "[ok] $Name count=$count keys=$keys"
        return $true
    }
    catch {
        $status = if ($_.Exception.Response) { [int]$_.Exception.Response.StatusCode } else { "ERR" }
        Write-Host "[fail] $Name HTTP $status $($_.Exception.Message)"
        return $false
    }
}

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

$BaseUrl = $BaseUrl.TrimEnd("/")
$ApiBase = "$BaseUrl/api/jvlang"
$ok = $true

Write-Host "[info] smoke target: $BaseUrl"
Write-Host "[info] user: $Username"

try {
    $body = @{ username = $Username; password = $Password } | ConvertTo-Json
    $login = Invoke-RestMethod -Uri "$ApiBase/auth/login" -Method Post -ContentType "application/json" -Body $body -TimeoutSec 15
    if (-not $login.access_token) {
        throw "login response missing access token"
    }
    $role = if ($login.user) { $login.user.role } else { "unknown" }
    Write-Host "[ok] login succeeded role=$role"
}
catch {
    $status = if ($_.Exception.Response) { [int]$_.Exception.Response.StatusCode } else { "ERR" }
    Write-Host "[fail] login HTTP $status $($_.Exception.Message)"
    exit 1
}

$headers = @{ Authorization = "Bearer $($login.access_token)" }

$checks = @(
    @{ name = "me"; path = "/auth/me" },
    @{ name = "products"; path = "/products" },
    @{ name = "platforms"; path = "/platforms" },
    @{ name = "tasks"; path = "/tasks" },
    @{ name = "agent status"; path = "/agent/status" },
    @{ name = "dashboard stats"; path = "/dashboard/stats" },
    @{ name = "content monitor stats"; path = "/content-monitor/stats" },
    @{ name = "shop accounts doudian"; path = "/shop-accounts?platform_code=doudian" }
)

foreach ($check in $checks) {
    $ok = (Invoke-Api -Name $check.name -Path $check.path -Headers $headers) -and $ok
}

if (-not $ok) {
    exit 1
}

Write-Host "[ok] production smoke passed"
