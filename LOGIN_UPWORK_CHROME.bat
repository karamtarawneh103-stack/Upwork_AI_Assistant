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

echo Checking the official Upwork MCP server configuration...
echo.
codex mcp list | findstr /i "upwork" >nul
if errorlevel 1 (
    echo Adding the official Upwork MCP server to Codex...
    codex mcp add upwork --url https://mcp.upwork.com/mcp
    if errorlevel 1 (
        echo ERROR: Could not add the official Upwork MCP server.
        pause
        exit /b 1
    )
) else (
    echo Upwork MCP is already configured.
)

echo.
echo Starting Upwork OAuth authentication...
echo The command will display an authorization URL.
echo Open it in Google Chrome, sign in to Upwork, and approve access.
echo Then paste the FULL redirect URL back into this window.
echo.
codex mcp login upwork --no-browser
if errorlevel 1 (
    echo.
    echo ERROR: Upwork OAuth authentication did not complete.
    pause
    exit /b 1
)

echo.
echo Upwork OAuth command completed. Verify with: codex mcp list
pause
endlocal
