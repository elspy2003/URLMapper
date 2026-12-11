<#
.SYNOPSIS
    Uninstall URLMapper for the current user.

.DESCRIPTION
    Removes the installed URLMapper.exe, the Start Menu shortcut and, when present,
    the desktop shortcut. Settings and certificates in %APPDATA%\URLMapper are kept
    unless -RemoveData is given.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\uninstall.ps1

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\uninstall.ps1 -RemoveData
#>
[CmdletBinding()]
param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\URLMapper"),
    [switch]$RemoveData
)

$ErrorActionPreference = "Stop"

$startLink = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\URLMapper.lnk"
$desktopLink = Join-Path ([Environment]::GetFolderPath("Desktop")) "URLMapper.lnk"

foreach ($link in @($startLink, $desktopLink)) {
    if (Test-Path -LiteralPath $link) {
        Remove-Item -LiteralPath $link -Force
        Write-Host "Removed shortcut: $link"
    }
}

if (Test-Path -LiteralPath $InstallDir) {
    Get-Process -Name "URLMapper" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 500
    Remove-Item -LiteralPath $InstallDir -Recurse -Force
    Write-Host "Removed install folder: $InstallDir"
}

if ($RemoveData) {
    $dataDir = Join-Path $env:APPDATA "URLMapper"
    if (Test-Path -LiteralPath $dataDir) {
        Remove-Item -LiteralPath $dataDir -Recurse -Force
        Write-Host "Removed settings and certificates: $dataDir"
    }
    Write-Host "Note: if you installed the local CA, remove it from the Windows certificate store as well"
    Write-Host "      (certmgr.msc -> Trusted Root Certification Authorities -> URLMapper Local CA)."
} else {
    Write-Host "Settings kept in %APPDATA%\URLMapper (use -RemoveData to delete them)."
}
