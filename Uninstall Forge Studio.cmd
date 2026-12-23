@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Forge Studio environment not found.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m forge.installer --uninstall
echo.
echo Shortcuts, startup entry, and Apps registration removed.
echo Your saved projects in data\projects.db were left untouched.
pause
