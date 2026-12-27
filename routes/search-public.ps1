# Run with PowerShell 7 on Windows. No key on the command line.
param(
    [Parameter(Mandatory)][string]$City,
    [Parameter(Mandatory)][string]$Place
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$path = Join-Path $root '.env.qianfan.dpapi'
$original = $env:QIANFAN_API_KEY
Push-Location -LiteralPath $root
try {
    if (-not $original -and (Test-Path -LiteralPath $path -PathType Leaf)) {
        $protected = Get-Content -LiteralPath $path -Raw
        $secret = ConvertTo-SecureString -String $protected.Trim()
        $env:QIANFAN_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
    }
    python -X utf8 -m routes.web_evidence $City $Place
    $result = $LASTEXITCODE
} finally {
    $env:QIANFAN_API_KEY = $original
    if ($secret) { $secret.Dispose() }
    Pop-Location
}
exit $result
