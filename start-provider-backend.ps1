param(
    [string]$Python = '.\.venv\Scripts\python.exe',
    [switch]$ReplaceDiditKey,
    [ValidateRange(1, 65535)][int]$Port = 8000
)

$ErrorActionPreference = 'Stop'

$backendUrl = "http://127.0.0.1:$Port"
try {
    $runningApi = Invoke-RestMethod "$backendUrl/openapi.json" -TimeoutSec 2
} catch {
    $runningApi = $null
}
if ($runningApi.info.title -eq 'BuhnRop Bank') {
    if ($ReplaceDiditKey) {
        throw "Stop the BuhnRop Bank backend on port $Port before replacing its Didit key."
    }
    Write-Host "BuhnRop Bank is already running at $backendUrl."
    return
}

$keyFile = Join-Path $PSScriptRoot '.didit-sandbox-key.dpapi'
$settings = 'DIDIT_API_KEY', 'BANK_LOCAL_TEST', 'BANK_PORT'
$previous = @{}
foreach ($name in $settings) {
    $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}

Push-Location $PSScriptRoot
try {
    if (-not (Get-Command $Python -ErrorAction SilentlyContinue)) {
        throw 'Python was not found. Set up the project environment or pass -Python with a configured interpreter.'
    }
    $saveKey = $ReplaceDiditKey -or -not (Test-Path -LiteralPath $keyFile)
    if ($saveKey) {
        $secret = Read-Host 'Replacement Didit sandbox API key (saved for this Windows user)' -AsSecureString
    } else {
        try {
            $secret = Get-Content -LiteralPath $keyFile -Raw | ConvertTo-SecureString
        } catch {
            throw 'Windows could not decrypt the saved Didit key. Run the launcher with -ReplaceDiditKey.'
        }
    }
    $credential = [pscredential]::new('didit', $secret)
    $key = $credential.GetNetworkCredential().Password.Trim()
    if (!$key.StartsWith('sk_test_')) {
        throw 'Enter a Didit sandbox key beginning with sk_test_.'
    }
    if ($saveKey) {
        $secret | ConvertFrom-SecureString | Set-Content -LiteralPath $keyFile -NoNewline
    }
    $env:DIDIT_API_KEY = $key
    Remove-Item Env:BANK_LOCAL_TEST -ErrorAction SilentlyContinue
    $env:BANK_PORT = "$Port"
    $xenditConfig = @()
    if (Test-Path -LiteralPath '.env.xendit') {
        $xenditConfig = @('--env-file', '.env.xendit')
    }
    & $Python -m uvicorn server:app --host 127.0.0.1 --port $Port @xenditConfig
    if ($LASTEXITCODE -ne 0) {
        throw "Uvicorn exited with code $LASTEXITCODE."
    }
}
finally {
    foreach ($name in $settings) {
        [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process')
    }
    Pop-Location
}
