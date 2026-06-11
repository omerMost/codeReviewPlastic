@echo off
setlocal
set "SCRIPT_DIR=%~dp0"

where pyw >nul 2>nul
if %errorlevel%==0 (
    start "" pyw "%SCRIPT_DIR%run_plastic_tool.pyw"
    exit /b 0
)

where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "%SCRIPT_DIR%run_plastic_tool.pyw"
    exit /b 0
)

where py >nul 2>nul
if %errorlevel%==0 (
    start "" py "%SCRIPT_DIR%plastic_tool.py"
    exit /b 0
)

echo Could not find pyw, pythonw, or py on PATH.
echo Install Python or launch plastic_tool.py manually.
pause
