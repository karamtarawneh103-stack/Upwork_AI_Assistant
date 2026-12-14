"""User-controlled Windows companion for syncing explicitly exported local records.

This agent never reads Chrome cookies, browser profiles, or Upwork session secrets.
It does not scrape Upwork or automate actions on the Upwork website.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import platform
import sys
from pathlib import Path
from typing import Any

import httpx

APP_DIR = Path(os.getenv("LOCALAPPDATA", Path.home() / ".local")) / "UpworkAIAssistant"
DEVICE_FILE = APP_DIR / "device.json"
SUPABASE_URL = os.getenv("SUPABASE_URL", "https://vwuzyxwmgrfwrdrwmirn.supabase.co").rstrip("/")
SUPABASE_PUBLISHABLE_KEY = os.getenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_lhGPUo9uBXmp3X1aak8mqg_MsGhjMkz")


class AgentError(RuntimeError):
    pass


def api_request(
    client: httpx.Client,
    method: str,
    path: str,
    token: str,
    payload: dict[str, Any] | None = None,
) -> Any:
    response = client.request(
        method,
        path,
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    if response.status_code >= 400:
        try:
            body = response.json()
            detail = body.get("detail", body)
        except ValueError:
            detail = response.text[:500]
        raise AgentError(f"API request failed ({response.status_code}): {detail}")
    if response.status_code == 204 or not response.content:
        return None
    return response.json()


def load_device() -> dict[str, str] | None:
    try:
        value = json.loads(DEVICE_FILE.read_text(encoding="utf-8"))
        if isinstance(value, dict) and isinstance(value.get("device_id"), str):
            return value
    except (OSError, ValueError):
        return None
    return None


def save_device(device_id: str, device_name: str) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    DEVICE_FILE.write_text(
        json.dumps({"device_id": device_id, "device_name": device_name}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def read_import_file(path: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AgentError(f"Could not read import file: {exc}") from exc
    if isinstance(data, dict):
        data = data.get("records")
    if not isinstance(data, list) or not data:
        raise AgentError("Import file must contain a non-empty JSON array (or an object with a records array).")
    if len(data) > 50:
        raise AgentError("A single sync is limited to 50 records.")
    records = []
    for index, item in enumerate(data, start=1):
        if not isinstance(item, dict):
            raise AgentError(f"Record {index} must be a JSON object.")
        title = item.get("title")
        description = item.get("description", "")
        if not isinstance(title, str) or not title.strip():
            raise AgentError(f"Record {index} has no valid title.")
        if not isinstance(description, str):
            raise AgentError(f"Record {index} description must be text.")
        original = item.get("original_payload", item)
        if not isinstance(original, dict):
            raise AgentError(f"Record {index} original_payload must be an object.")
        records.append({
            "title": title.strip(),
            "description": description,
            "original_payload": original,
        })
    return records


def authenticate_user() -> str:
    """Sign in directly to Supabase; credentials and access token remain memory-only."""
    email = input("Supabase account email: ").strip()
    password = getpass.getpass("Supabase account password (not stored): ")
    if not email or not password:
        raise AgentError("Email and password are required.")
    try:
        response = httpx.post(
            f"{SUPABASE_URL}/auth/v1/token",
            params={"grant_type": "password"},
            headers={"apikey": SUPABASE_PUBLISHABLE_KEY},
            json={"email": email, "password": password},
            timeout=20.0,
        )
    except httpx.HTTPError as exc:
        raise AgentError("Could not reach Supabase Auth.") from exc
    if response.status_code >= 400:
        raise AgentError("Supabase sign-in failed. Check the email, password, and account confirmation.")
    token = response.json().get("access_token")
    if not isinstance(token, str) or not token:
        raise AgentError("Supabase Auth did not return an access token.")
    return token


def run(args: argparse.Namespace) -> int:
    base_url = args.api_url.rstrip("/")
    token = authenticate_user()
    name = args.device_name or f"{platform.node()} (Windows Agent)"
    with httpx.Client(base_url=base_url, timeout=20.0) as client:
        device = load_device()
        if args.register or not device:
            registered = api_request(client, "POST", "/api/v1/agent-devices", token, {"device_name": name})
            if not isinstance(registered, list) or not registered:
                raise AgentError("The API did not return a registered device.")
            device = {"device_id": registered[0]["id"], "device_name": name}
            save_device(device["device_id"], name)
            print(f"Registered device: {device['device_name']} ({device['device_id']})")
        api_request(client, "POST", f"/api/v1/agent-devices/{device['device_id']}/heartbeat", token)
        print("Device heartbeat confirmed.")

        if args.sync_json:
            records = read_import_file(Path(args.sync_json))
            started = api_request(
                client, "POST", "/api/v1/agent-sync-runs", token,
                {"device_id": device["device_id"]},
            )
            if not isinstance(started, list) or not started:
                raise AgentError("The API did not create a sync run.")
            run_id = started[0]["id"]
            try:
                imported = api_request(
                    client, "POST", "/api/v1/my-opportunities/import", token,
                    {"records": records},
                )
                received = len(imported) if isinstance(imported, list) else 0
                api_request(
                    client, "PATCH", f"/api/v1/agent-sync-runs/{run_id}", token,
                    {"status": "completed", "records_received": received,
                     "message": "User-provided local import; not verified as live Upwork data."},
                )
                print(f"Imported {received} user-provided local records.")
            except Exception as exc:
                api_request(
                    client, "PATCH", f"/api/v1/agent-sync-runs/{run_id}", token,
                    {"status": "failed", "records_received": 0, "message": str(exc)[:900]},
                )
                raise
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Upwork AI Assistant Windows Agent")
    parser.add_argument("--api-url", default=os.getenv("UPWORK_API_BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--register", action="store_true", help="Register this Windows device again.")
    parser.add_argument("--device-name", help="Human-readable device name.")
    parser.add_argument("--sync-json", help="Import a JSON file of records explicitly exported/provided by you.")
    args = parser.parse_args()
    try:
        return run(args)
    except (AgentError, httpx.HTTPError, KeyError) as exc:
        print(f"Agent error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
