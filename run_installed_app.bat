@echo off
setlocal

set "APP_EXE=%~dp0installed\PlasticAIReview.exe"

if exist "%APP_EXE%" (
    start "" "%APP_EXE%"
    exit /b 0
)

echo Installed app was not found:
echo %APP_EXE%
echo.
choice /M "Build and install it now"
if errorlevel 2 exit /b 1

call "%~dp0update_installed_app.bat" -Launch
exit /b %errorlevel%
