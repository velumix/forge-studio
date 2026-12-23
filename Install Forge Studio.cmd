@echo off
setlocal
cd /d "%~dp0"
echo ============================================================
echo   Forge Studio 2.1 - Native Windows Installer
echo ============================================================
if not exist ".venv\Scripts\python.exe" (
    echo Syncing Python environment with uv...
    uv sync --frozen --no-dev
    if errorlevel 1 (
        echo Could not set up Forge Studio. Check that uv is installed.
        pause
        exit /b 1
    )
)
".venv\Scripts\python.exe" -m forge.installer --launch %*
if errorlevel 1 (
    echo.
    echo Installation encountered an error.
    pause
    exit /b 1
)
echo.
echo Forge Studio is installed and running in the system tray!
echo Press Ctrl+Alt+F anytime to summon or hide Forge Studio.
timeout /t 4 >nul
