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
import time
from pathlib import Path
from typing import Any

import httpx

# Allow running this file directly while importing the repository's read-only MCP adapter.
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from mcp_adapter import CodexMCPAdapter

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


def validate_job_request(tool: str, arguments: dict[str, Any]) -> None:
    """Allow only explicit read-only Upwork search and one-job detail requests."""
    if tool != "find_jobs" or not isinstance(arguments, dict):
        raise AgentError("Queue job did not contain an allowed find_jobs request.")
    action = arguments.get("action")
    if action not in {"search", "smart_search", "get"}:
        raise AgentError("Only read-only Upwork job search and get actions are allowed.")
    params = arguments.get("params") if isinstance(arguments.get("params"), dict) else {}
    if action == "get" and not (params.get("id") or params.get("job_id")):
        raise AgentError("A get request must include the exact Upwork job ID or URL.")


def poll_search_jobs(
    client: httpx.Client,
    token: str,
    device_id: str,
    poll_interval: int = 5,
) -> int:
    """Run only explicitly queued, read-only Upwork search and detail requests on this Windows device."""
    adapter = CodexMCPAdapter(timeout=120)
    status = adapter.health_check()
    if not status.get("ok") or status.get("mcp") != "configured":
        raise AgentError(
            "The official Upwork MCP server is not configured in Codex. Run LOGIN_UPWORK_CHROME.bat first."
        )
    # A real, read-only account lookup verifies OAuth; CLI configuration text alone is not proof.
    account_check = adapter.call("list_accounts", {})
    if not account_check.ok:
        raise AgentError(
            "Upwork MCP OAuth could not be verified by list_accounts. Complete LOGIN_UPWORK_CHROME.bat first. "
            + (account_check.error or "")
        )

    print("Upwork MCP OAuth verified by a live read-only account lookup. Waiting for user-requested search jobs. Press Ctrl+C to stop.")
    while True:
        api_request(client, "POST", f"/api/v1/agent-devices/{device_id}/heartbeat", token)
        claimed = api_request(client, "POST", f"/api/v1/agent-devices/{device_id}/jobs/next", token)
        job = claimed[0] if isinstance(claimed, list) and claimed else None
        if not job:
            time.sleep(max(2, min(poll_interval, 60)))
            continue

        job_id = job.get("id")
        request_payload = job.get("request_payload") or {}
        tool = request_payload.get("tool")
        arguments = request_payload.get("arguments")
        print(f"Claimed user-requested Upwork job {job_id}.")
        try:
            validate_job_request(tool, arguments)
            result = adapter.call(tool, arguments)
            if not result.ok:
                api_request(
                    client, "PATCH", f"/api/v1/agent-jobs/{job_id}", token,
                    {"status": "failed", "error_message": (result.error or "Upwork MCP request failed.")[:1000]},
                )
                print(f"Upwork job request {job_id} failed: {result.error}")
                continue

            try:
                parsed = json.loads(result.text)
            except json.JSONDecodeError:
                parsed = {"raw_text": result.text[:20000]}
            if isinstance(parsed, list):
                result_payload = {"results": parsed}
            elif isinstance(parsed, dict):
                result_payload = parsed
            else:
                result_payload = {"data": parsed}
            api_request(
                client, "PATCH", f"/api/v1/agent-jobs/{job_id}", token,
                {"status": "completed", "result_payload": result_payload},
            )
            action_name = arguments.get("action", "job")
            print(f"Upwork {action_name} request {job_id} completed with a response from the configured MCP tool.")
        except Exception as exc:
            api_request(
                client, "PATCH", f"/api/v1/agent-jobs/{job_id}", token,
                {"status": "failed", "error_message": str(exc)[:1000]},
            )
            print(f"Upwork job request {job_id} failed: {exc}", file=sys.stderr)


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
        if args.poll:
            poll_search_jobs(client, token, device["device_id"], args.poll_interval)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Upwork AI Assistant Windows Agent")
    parser.add_argument("--api-url", default=os.getenv("UPWORK_API_BASE_URL", "https://upwork-ai-assistant-api-pvoy.onrender.com"))
    parser.add_argument("--register", action="store_true", help="Register this Windows device again.")
    parser.add_argument("--device-name", help="Human-readable device name.")
    parser.add_argument("--sync-json", help="Import a JSON file of records explicitly exported/provided by you.")
    parser.add_argument("--poll", action="store_true", help="Poll the cloud queue for user-requested read-only Upwork searches.")
    parser.add_argument("--poll-interval", type=int, default=5, help="Seconds between empty queue checks (2-60).")
    args = parser.parse_args()
    try:
        return run(args)
    except KeyboardInterrupt:
        print("\\nWindows companion stopped by the user.")
        return 130
    except (AgentError, httpx.HTTPError, KeyError) as exc:
        print(f"Agent error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
