@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    uv sync --frozen --no-dev
    if errorlevel 1 (
        echo Could not set up Forge Studio. Check that uv is installed.
        pause
        exit /b 1
    )
)
if /i "%~1"=="--tray" (
    start "" ".venv\Scripts\pythonw.exe" -m forge --tray
) else (
    start "" ".venv\Scripts\pythonw.exe" -m forge
)
