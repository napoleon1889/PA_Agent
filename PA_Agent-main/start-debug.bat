@echo off
chcp 65001 >nul
cd /d "%~dp0"

REM Check if virtual environment exists
if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found: .venv\Scripts\python.exe
    echo Please run: python -m venv .venv
    pause
    exit /b 1
)

if not exist "run.py" (
    echo [ERROR] run.py not found in current directory
    pause
    exit /b 1
)

echo ==========================================
echo   PA Agent - Debug Mode
echo   Press Ctrl+C to stop
echo ==========================================
echo.

REM Launch with console window (shows logs)
".venv\Scripts\python.exe" run.py

pause
