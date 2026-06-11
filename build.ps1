# One-command build script for Plastic AI Review
# Usage: .\build.ps1

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Write-Host "=== Plastic AI Review - Build ===" -ForegroundColor Cyan

python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing build dependencies..." -ForegroundColor Yellow
    python -m pip install pyinstaller pillow
}

python build_windows_app.py
if ($LASTEXITCODE -ne 0) {
    Write-Host "Build FAILED." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Build complete: dist\PlasticAIReview.exe" -ForegroundColor Green
