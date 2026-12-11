<#
.SYNOPSIS
    Build the portable zip for URLMapper.

.DESCRIPTION
    Stages URLMapper.exe together with install.ps1, uninstall.ps1 and 使用说明.txt,
    then writes dist\URLMapper-<version>-portable.zip.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File deploy\make-portable.ps1
#>
[CmdletBinding()]
param(
    [string]$Version = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root "dist\URLMapper.exe"
if (-not (Test-Path -LiteralPath $exe)) {
    throw "dist\URLMapper.exe not found. Run build.ps1 first."
}

if (-not $Version) {
    $init = Join-Path $root "urlmapper\__init__.py"
    $match = Select-String -LiteralPath $init -Pattern '__version__\s*=\s*"([^"]+)"'
    if ($match) { $Version = $match.Matches[0].Groups[1].Value } else { $Version = "dev" }
}

$stage = Join-Path $root "build\portable"
if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
New-Item -ItemType Directory -Force -Path $stage | Out-Null

Copy-Item -LiteralPath $exe -Destination (Join-Path $stage "URLMapper.exe")
Copy-Item -LiteralPath (Join-Path $root "deploy\install.ps1") -Destination $stage
Copy-Item -LiteralPath (Join-Path $root "deploy\uninstall.ps1") -Destination $stage
Copy-Item -LiteralPath (Join-Path $root "deploy\使用说明.txt") -Destination $stage

$zip = Join-Path $root "dist\URLMapper-$Version-portable.zip"
if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }
Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $zip -CompressionLevel Optimal
Write-Host "Portable package: $zip"
Get-FileHash -LiteralPath $zip -Algorithm SHA256 | Format-List
