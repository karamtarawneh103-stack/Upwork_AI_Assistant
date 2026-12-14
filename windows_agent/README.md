# Windows Agent

A lightweight, user-controlled companion for the Upwork AI Assistant.

## Current supported workflow

- Register this Windows device with the signed-in Supabase user.
- Send a heartbeat for the registered device.
- Import a JSON file explicitly exported or prepared by the user into the user's private workspace.
- Record each import as a sync run.

The current import endpoint forcibly labels imported records as `user_local`. It does not verify that records came from Upwork and must not be described as live Upwork opportunities.

## Security boundaries

- The Supabase access token is requested interactively with a hidden prompt and is never written to disk.
- Only the device ID and display name are stored under `%LOCALAPPDATA%\\UpworkAIAssistant\\device.json`.
- No Chrome cookies, browser profiles, passwords, or Upwork session secrets are read or transmitted.
- This agent does not scrape Upwork, bypass access controls, or automate applications/messages.
- Use only data you are authorized to export or enter.

## Requirements

Python 3.11+ and the repository root requirements:

```powershell
py -m pip install -r requirements.txt
```

## Run

The companion connects to the deployed API by default. For local development, override it with `--api-url http://127.0.0.1:8000`.

Register the device (normally automatic on the first `--poll` run):

```powershell
py windows_agent/agent.py --register
```

Import a user-provided JSON file:

```powershell
py windows_agent/agent.py --sync-json .\\my-opportunities.json
```

The Agent signs in directly to the dedicated Supabase Auth endpoint. The email and password are entered interactively; the password and returned access token remain in memory and are never persisted.

## JSON format

```json
[
  {
    "title": "Title copied or entered by the user",
    "description": "Description copied or entered by the user",
    "original_payload": {
      "source_note": "User-provided content"
    }
  }
]
```

Maximum 50 records per import. The file is local input; it is not uploaded as a raw file, only the selected record fields are sent to the user's authenticated workspace.

## Official Upwork MCP search bridge

The companion can now poll the authenticated cloud queue for explicitly requested job searches:

1. Install Python dependencies as shown above.
2. Run `LOGIN_UPWORK_CHROME.bat` and complete the official Upwork OAuth flow (Codex CLI must be installed).
3. Sign in to the Upwork AI Assistant using the same app account used in the browser.
4. Run `RUN_UPWORK_AGENT.bat` from the repository root. It creates a local Python 3.11 virtual environment, installs the pinned project requirements, signs in to the same Supabase app account, registers this device automatically on first use, and connects to the deployed API. Keep its window open while searching.

The first run registers this Windows device if needed. The companion then polls only jobs belonging to the signed-in app user and this device. It executes only the allowlisted `find_jobs` read actions (`search` and `smart_search`) through the locally authenticated Codex/Upwork MCP connection. Stop polling with Ctrl+C.

The Upwork OAuth credentials remain managed locally by Codex. They are never copied to Supabase or Render. Search results are returned to the signed-in user's private workspace. The web UI does not fabricate results when the companion is offline.



## Standalone Windows GUI executable

GitHub Actions builds `UpworkAIConnector.exe` on Windows and publishes it as the
`UpworkAIConnector-Windows-x64` workflow artifact. Download the artifact from the
latest successful Application checks run and extract the ZIP. The executable
provides the OAuth and app-account setup screens and keeps the local read-only
search companion connected while it is open.

The GUI executable bundles Python, the companion code, and the complete official
Windows x64 Codex standalone runtime downloaded from OpenAI during the trusted
GitHub Actions build. On first launch it extracts that runtime into
%LOCALAPPDATA%\\UpworkAIAssistant\\codex-runtime; users do not need to install
Python, Git, or Codex separately. Codex user configuration and OAuth credentials
remain in the user's %USERPROFILE%\\.codex directory and are never bundled,
copied to the app server, or included in the EXE. The GUI opens the official
authorization page and guides the user through the redirect step. Each build
artifact contains the Codex version resolved by the official installer.
