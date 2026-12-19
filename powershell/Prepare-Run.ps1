# Prepare-Run.ps1 - manifeste + SHA-256, compatible Windows PowerShell 5.1
param(
    [string]$Root = (Split-Path -Parent $PSScriptRoot),
    [string]$Output = ""
)
$ErrorActionPreference = "Stop"
if (-not $Output) { $Output = Join-Path $Root "output\run-manifest.json" }
$folders = @("data\landing", "data\generated") | ForEach-Object { Join-Path $Root $_ } |
    Where-Object { Test-Path $_ }
$files = @()
foreach ($folder in $folders) {
    Get-ChildItem -Path $folder -Recurse -File | ForEach-Object {
        $hash = Get-FileHash -Path $_.FullName -Algorithm SHA256
        $files += [ordered]@{
            path = $_.FullName.Substring($Root.Length).TrimStart("\")
            bytes = $_.Length
            sha256 = $hash.Hash.ToLower()
            last_write_utc = $_.LastWriteTimeUtc.ToString("o")
        }
    }
}
$manifest = [ordered]@{
    generated_at_utc = (Get-Date).ToUniversalTime().ToString("o")
    warning = "Demonstration data only - simulated portfolio, public ECB reference data"
    files = $files
}
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Output) | Out-Null
$manifest | ConvertTo-Json -Depth 5 | Set-Content -Path $Output -Encoding UTF8
Write-Host "Manifest: $Output ($($files.Count) files)"
