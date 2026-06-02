@echo off
chcp 65001 >nul
cd /d "%~dp0"

REM Check if virtual environment exists
if not exist ".venv\Scripts\pythonw.exe" (
    echo [ERROR] Virtual environment not found: .venv\Scripts\pythonw.exe
    echo Please run: python -m venv .venv
    pause
    exit /b 1
)

REM Check if run.py exists
if not exist "run.py" (
    echo [ERROR] run.py not found in current directory
    pause
    exit /b 1
)

REM Launch PA Agent (no console window)
".venv\Scripts\pythonw.exe" run.py

if errorlevel 1 (
    echo [ERROR] PA Agent failed to start
    pause
    exit /b 1
)
