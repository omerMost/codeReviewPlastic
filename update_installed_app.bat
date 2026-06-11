@echo off
setlocal

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0update_installed_app.ps1" %*
if errorlevel 1 (
    echo.
    echo Update failed.
    pause
    exit /b 1
)

echo.
echo Installed app updated successfully.
pause
