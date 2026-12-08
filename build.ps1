# Build a single-file URLMapper.exe with PyInstaller.
# Usage:  powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
$dist = Join-Path $root 'dist'
$work = Join-Path $root 'build'
New-Item -ItemType Directory -Force -Path $dist | Out-Null

python -m PyInstaller `
    --noconfirm --clean --onefile --windowed `
    --name URLMapper `
    --icon (Join-Path $root 'assets\icon.ico') `
    --add-data "$(Join-Path $root 'assets\icon.ico');assets" `
    --distpath $dist `
    --workpath $work `
    --specpath $work `
    --exclude-module tkinter `
    (Join-Path $root 'app.py')

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE"
}
Write-Host "Built: $(Join-Path $dist 'URLMapper.exe')"
