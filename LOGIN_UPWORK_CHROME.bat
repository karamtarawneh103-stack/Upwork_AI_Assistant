
@echo off
setlocal
title Upwork - Chrome Login

set "CHROME=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"

if not exist "%CHROME%" set "CHROME=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" set "CHROME=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"

if not exist "%CHROME%" (
    echo ERROR: Google Chrome not found.
    pause
    exit /b 1
)

where codex >nul 2>&1
if errorlevel 1 (
    echo ERROR: Codex CLI is not installed or not in PATH.
    pause
    exit /b 1
)

echo Starting Upwork authentication...
echo.
echo Copy the authentication URL shown below.
echo Open it in Google Chrome.
echo Complete login and authorization.
echo Then paste the FULL redirect URL back into this window.
echo.

codex mcp login upwork --no-browser

echo.
echo Authentication command finished.
pause
endlocal
