
@echo off
setlocal
title Upwork AI Assistant

cd /d "%~dp0"
if errorlevel 1 (
    echo ERROR: Cannot access program folder.
    pause
    exit /b 1
)

REM Portable Python
set "PYTHON_EXE=C:\Users\hatem.tarawneh\Documents\WPy64-314100\python\python.exe"
set "CODEX_EXE=%LOCALAPPDATA%\Programs\OpenAI\Codex\bin\codex.exe"

REM Locate Google Chrome
set "CHROME_EXE=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"

if not exist "%CHROME_EXE%" (
    set "CHROME_EXE=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
)

if not exist "%CHROME_EXE%" (
    set "CHROME_EXE=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
)

if not exist "%CHROME_EXE%" (
    echo WARNING: Google Chrome was not found. PDF export and browser links will be unavailable.
)

if not exist "%PYTHON_EXE%" (
    echo ERROR: Portable Python was not found.
    echo %PYTHON_EXE%
    pause
    exit /b 1
)

where codex >nul 2>&1
if errorlevel 1 if not exist "%CODEX_EXE%" (
    echo WARNING: Codex CLI was not found. The local workspace will still start,
    echo but live Upwork MCP reads and AI translation will be unavailable.
) else (
    set "PATH=%LOCALAPPDATA%\Programs\OpenAI\Codex\bin;%PATH%"
)

REM Prefer Chrome for browser launches by supported applications
set "BROWSER=%CHROME_EXE%"
set "CHROME_PATH=%CHROME_EXE%"

echo ========================================
echo       Upwork AI Assistant
echo ========================================
echo.
echo Python:
"%PYTHON_EXE%" --version
echo.
echo Checking Codex CLI and configured MCP server...
where codex >nul 2>&1
if not errorlevel 1 (
    codex --version
    codex mcp list
) else if exist "%CODEX_EXE%" (
    "%CODEX_EXE%" --version
    "%CODEX_EXE%" mcp list
) else (
    echo Codex CLI unavailable; continuing in local-only mode.
)
echo.
echo Chrome:
echo "%CHROME_EXE%"
echo.
echo Starting assistant...
echo.

"%PYTHON_EXE%" "%~dp0setup_upwork_assistant.py"

if errorlevel 1 (
    echo.
    echo ERROR: Assistant stopped with an error.
    pause
    exit /b 1
)

endlocal
