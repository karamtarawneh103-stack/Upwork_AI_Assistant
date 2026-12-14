@echo off
setlocal EnableExtensions
title Upwork AI Assistant

cd /d "%~dp0"
if errorlevel 1 (
    echo ERROR: Cannot access program folder.
    pause
    exit /b 1
)

REM Locate Python without binding the app to one Windows username or folder.
set "PYTHON_CMD="
where py >nul 2>&1
if not errorlevel 1 (
    py -3 --version >nul 2>&1
    if not errorlevel 1 set "PYTHON_CMD=py -3"
)
if not defined PYTHON_CMD (
    where python >nul 2>&1
    if not errorlevel 1 (
        python --version >nul 2>&1
        if not errorlevel 1 set "PYTHON_CMD=python"
    )
)
if not defined PYTHON_CMD (
    echo ERROR: Python 3 was not found.
    echo Install Python 3 and enable the Python Launcher or add python.exe to PATH.
    pause
    exit /b 1
)

REM Locate Codex CLI. The application remains local-only if it is unavailable.
set "CODEX_EXE=%LOCALAPPDATA%\Programs\OpenAI\Codex\bin\codex.exe"
where codex >nul 2>&1
if errorlevel 1 if exist "%CODEX_EXE%" (
    set "PATH=%LOCALAPPDATA%\Programs\OpenAI\Codex\bin;%PATH%"
)

REM Locate Google Chrome for browser links and PDF export.
set "CHROME_EXE=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME_EXE%" set "CHROME_EXE=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME_EXE%" set "CHROME_EXE=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME_EXE%" echo WARNING: Google Chrome was not found.

set "BROWSER=%CHROME_EXE%"
set "CHROME_PATH=%CHROME_EXE%"

echo ========================================
echo       Upwork AI Assistant
echo ========================================
echo.
echo Python:
%PYTHON_CMD% --version
echo.
echo Codex CLI and configured MCP:
where codex >nul 2>&1
if not errorlevel 1 (
    codex --version
    codex mcp list
) else (
    echo Codex CLI unavailable. The app can open in local-only mode.
)
echo.
echo Chrome:
echo "%CHROME_EXE%"
echo.
echo Starting assistant...
echo.

%PYTHON_CMD% "%~dp0setup_upwork_assistant.py"
if errorlevel 1 (
    echo.
    echo ERROR: Assistant stopped with an error.
    pause
    exit /b 1
)

endlocal
