@echo off
setlocal EnableExtensions
title Upwork AI Assistant - Windows Companion
cd /d "%~dp0"

where py >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python Launcher (py) was not found. Install Python 3.11 or later.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating the local Python environment...
    py -3.11 -m venv .venv
    if errorlevel 1 (
        echo ERROR: Python 3.11 was not found. Install Python 3.11 and try again.
        pause
        exit /b 1
    )
)

echo Installing/checking required packages...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: Could not install the required Python packages.
    pause
    exit /b 1
)

echo.
echo Starting the Upwork AI Assistant Windows companion...
echo Keep this window open while using live Upwork search. Press Ctrl+C to stop.
echo.
".venv\Scripts\python.exe" windows_agent\agent.py --poll
set "RESULT=%ERRORLEVEL%"
echo.
if not "%RESULT%"=="0" echo Companion exited with code %RESULT%.
pause
exit /b %RESULT%
