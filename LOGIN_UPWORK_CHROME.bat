@echo off
setlocal EnableExtensions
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
    set "CODEX_DIR=%LOCALAPPDATA%\Programs\OpenAI\Codex\bin"
    if exist "%CODEX_DIR%\codex.exe" set "PATH=%CODEX_DIR%;%PATH%"
)
where codex >nul 2>&1
if errorlevel 1 (
    echo ERROR: Codex CLI was not found in PATH or its standard Windows install folder.
    pause
    exit /b 1
)

echo Starting Upwork authentication...
echo.
echo The command will display an authorization URL.
echo Copy that URL and open it in Google Chrome.
echo Complete login and authorization.
echo Then paste the FULL redirect URL back into this window.
echo.
codex mcp login upwork --no-browser

echo.
echo Authentication command finished. Check the output above for errors.
pause
endlocal
