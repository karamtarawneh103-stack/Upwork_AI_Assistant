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

Start the API locally (until the Render service is connected):

```powershell
py -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

Register the device:

```powershell
py windows_agent/agent.py --register
```

Import a user-provided JSON file:

```powershell
py windows_agent/agent.py --sync-json .\\my-opportunities.json
```

The Agent signs in directly to the dedicated Supabase Auth endpoint. The email and password are entered interactively; the password and returned access token remain in memory and are never persisted. After Render is connected, supply its API base URL with `UPWORK_API_BASE_URL` or `--api-url`.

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
