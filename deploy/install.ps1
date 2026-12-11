<#
.SYNOPSIS
    Install URLMapper for the current user (no administrator required).

.DESCRIPTION
    Copies URLMapper.exe to %LOCALAPPDATA%\Programs\URLMapper, creates a Start Menu
    shortcut (and optionally a desktop shortcut), and can pre-configure a mirror rule
    for one application.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\install.ps1

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\install.ps1 -AppPath "D:\Program Files\Strata\strata-desktop.exe" -DesktopShortcut
#>
[CmdletBinding()]
param(
    [string]$AppPath = "",
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\URLMapper"),
    [switch]$DesktopShortcut
)

$ErrorActionPreference = "Stop"

$source = Join-Path $PSScriptRoot "URLMapper.exe"
if (-not (Test-Path -LiteralPath $source)) {
    throw "URLMapper.exe was not found next to install.ps1. Extract the whole portable zip first."
}

New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
$target = Join-Path $InstallDir "URLMapper.exe"
Copy-Item -LiteralPath $source -Destination $target -Force

$shell = New-Object -ComObject WScript.Shell
$startMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
New-Item -ItemType Directory -Force -Path $startMenu | Out-Null
$startLink = Join-Path $startMenu "URLMapper.lnk"
$shortcut = $shell.CreateShortcut($startLink)
$shortcut.TargetPath = $target
$shortcut.WorkingDirectory = $InstallDir
$shortcut.IconLocation = "$target,0"
$shortcut.Description = "URLMapper - per-app download URL viewer and redirector"
$shortcut.Save()
Write-Host "Start Menu shortcut: $startLink"

if ($DesktopShortcut) {
    $desktop = [Environment]::GetFolderPath("Desktop")
    $desktopLink = Join-Path $desktop "URLMapper.lnk"
    $shortcut = $shell.CreateShortcut($desktopLink)
    $shortcut.TargetPath = $target
    $shortcut.WorkingDirectory = $InstallDir
    $shortcut.IconLocation = "$target,0"
    $shortcut.Description = "URLMapper"
    $shortcut.Save()
    Write-Host "Desktop shortcut: $desktopLink"
}

if ($AppPath) {
    if (-not (Test-Path -LiteralPath $AppPath)) {
        Write-Warning "AppPath does not exist: $AppPath (configuration skipped)"
    } else {
        $dataDir = Join-Path $env:APPDATA "URLMapper"
        $config = Join-Path $dataDir "config.json"
        if (Test-Path -LiteralPath $config) {
            Write-Host "Existing configuration kept: $config"
        } else {
            New-Item -ItemType Directory -Force -Path $dataDir | Out-Null
            $appName = Split-Path -Leaf $AppPath
            $appId = [guid]::NewGuid().ToString("N")
            $payload = [ordered]@{
                version          = 1
                window           = [ordered]@{}
                theme            = "dark"
                minimize_to_tray = $false
                apps             = @(
                    [ordered]@{
                        id           = $appId
                        name         = $appName
                        path         = $AppPath
                        args         = ""
                        port         = 8899
                        mitm         = $true
                        use_upstream = $false
                        upstream     = ""
                        rules        = @(
                            [ordered]@{
                                from                 = "https://huggingface.co"
                                to                   = "https://hf-mirror.com"
                                enabled              = $true
                                ignore_upstream_cert = $false
                                send_target_host     = $true
                                note                 = ""
                            }
                        )
                    }
                )
            }
            $json = $payload | ConvertTo-Json -Depth 8
            # UTF-8 without BOM: the app reads config.json as plain UTF-8
            [System.IO.File]::WriteAllText($config, $json, (New-Object System.Text.UTF8Encoding($false)))
            Write-Host "Preset configuration written: $config"
            Write-Host "  app: $AppPath"
            Write-Host "  rule: https://huggingface.co -> https://hf-mirror.com (Host rewrite, HTTPS decryption on)"
        }
    }
}

Write-Host ""
Write-Host "Done. Next steps:"
Write-Host "  1. Open URLMapper from the Start Menu."
Write-Host "  2. Open Certificate -> Install the local CA once (needed for HTTPS decryption)."
Write-Host "  3. Click Start application, then use your program as usual."
Write-Host "  4. Close the program that URLMapper launched; uninstall with uninstall.ps1."
