# Build the latest Plastic AI Review exe and update the repo-local installation.
# Usage:
#   .\update_installed_app.ps1
#   .\update_installed_app.ps1 -Launch

param(
    [string]$InstallDir = "",
    [switch]$Launch,
    [switch]$NoDesktopShortcut,
    [switch]$NoStartMenuShortcut,
    [switch]$NoBuild
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if ([string]::IsNullOrWhiteSpace($InstallDir)) {
    $InstallDir = Join-Path $RootDir "installed"
}

$AppName = "PlasticAIReview"
$ExeName = "$AppName.exe"
$BuildScript = Join-Path $RootDir "build.ps1"
$BuiltExe = Join-Path $RootDir "dist\$ExeName"
$InstalledExe = Join-Path $InstallDir $ExeName
$SourceConfig = Join-Path $RootDir "plastic_tool_config.json"
$InstalledConfig = Join-Path $InstallDir "plastic_tool_config.json"

function Write-Step {
    param([string]$Message)
    Write-Host ""
    Write-Host $Message -ForegroundColor Cyan
}

function New-AppShortcut {
    param(
        [string]$ShortcutPath,
        [string]$TargetPath,
        [string]$WorkingDirectory
    )

    $ShortcutDir = Split-Path -Parent $ShortcutPath
    New-Item -ItemType Directory -Path $ShortcutDir -Force | Out-Null

    $Shell = New-Object -ComObject WScript.Shell
    $Shortcut = $Shell.CreateShortcut($ShortcutPath)
    $Shortcut.TargetPath = $TargetPath
    $Shortcut.WorkingDirectory = $WorkingDirectory
    $Shortcut.IconLocation = "$TargetPath,0"
    $Shortcut.Description = "Plastic AI Review"
    $Shortcut.Save()
}

Write-Host "=== Plastic AI Review - Install/Update ===" -ForegroundColor Cyan

if (-not $NoBuild) {
    if (-not (Test-Path -LiteralPath $BuildScript)) {
        throw "Missing build script: $BuildScript"
    }

    Write-Step "Building latest exe..."
    & powershell -NoProfile -ExecutionPolicy Bypass -File $BuildScript
    if ($LASTEXITCODE -ne 0) {
        throw "Build failed with exit code $LASTEXITCODE"
    }
}

if (-not (Test-Path -LiteralPath $BuiltExe)) {
    throw "Built exe was not found: $BuiltExe"
}

Write-Step "Updating installed files..."
New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null

$Running = Get-Process -Name $AppName -ErrorAction SilentlyContinue
if ($Running) {
    Write-Host "Stopping running $AppName process before replacing the exe..."
    $Running | Stop-Process -Force
    Start-Sleep -Milliseconds 500
}

Copy-Item -LiteralPath $BuiltExe -Destination $InstalledExe -Force

if ((Test-Path -LiteralPath $SourceConfig) -and -not (Test-Path -LiteralPath $InstalledConfig)) {
    Copy-Item -LiteralPath $SourceConfig -Destination $InstalledConfig -Force
    Write-Host "Copied initial config file."
} elseif (Test-Path -LiteralPath $InstalledConfig) {
    Write-Host "Kept existing installed config file."
}

if (-not $NoStartMenuShortcut) {
    $StartMenuShortcut = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Plastic AI Review.lnk"
    New-AppShortcut -ShortcutPath $StartMenuShortcut -TargetPath $InstalledExe -WorkingDirectory $InstallDir
    Write-Host "Updated Start Menu shortcut: $StartMenuShortcut"
}

if (-not $NoDesktopShortcut) {
    $DesktopShortcut = Join-Path ([Environment]::GetFolderPath("Desktop")) "Plastic AI Review.lnk"
    New-AppShortcut -ShortcutPath $DesktopShortcut -TargetPath $InstalledExe -WorkingDirectory $InstallDir
    Write-Host "Updated Desktop shortcut: $DesktopShortcut"
}

Write-Step "Done."
Write-Host "Installed exe: $InstalledExe" -ForegroundColor Green

if ($Launch) {
    Start-Process -FilePath $InstalledExe -WorkingDirectory $InstallDir
}
