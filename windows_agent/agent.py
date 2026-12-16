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
from urllib.parse import quote
import time
from pathlib import Path
from typing import Any

import httpx

# Allow running this file directly while importing the repository's read-only MCP adapter.
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from mcp_adapter import CodexMCPAdapter
from job_search import JobReadError, decode_mcp_response, normalize_upwork_job, unwrap_mcp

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


def resolve_freelancer_account(response_text: str) -> tuple[str, str]:
    """Resolve exactly one eligible Freelancer account; never guess an org_uid or role."""
    try:
        payload = decode_mcp_response(response_text)
    except JobReadError as exc:
        raise AgentError(f"Could not parse the Upwork account response: {exc}") from exc

    candidates: list[tuple[str, str]] = []
    visited: set[int] = set()

    def visit(value: Any) -> None:
        if isinstance(value, (dict, list)):
            marker = id(value)
            if marker in visited:
                return
            visited.add(marker)
        if isinstance(value, dict):
            org_uid = value.get("org_uid") or value.get("orgUid")
            role = value.get("role") or value.get("account_role") or value.get("account_type") or value.get("type")
            roles = value.get("roles")
            role_values = [str(item).casefold() for item in roles] if isinstance(roles, list) else []
            role_text = str(role or "").casefold()
            role_label = str(value.get("role_label") or value.get("roleLabel") or "").casefold()
            is_freelancer = (
                role_text in {"freelancer", "talent"}
                or role_label == "freelancer"
                or "freelancer" in role_values
                or "talent" in role_values
            )
            if org_uid and is_freelancer:
                candidates.append((str(org_uid), "freelancer"))
            for nested in value.values():
                visit(nested)
        elif isinstance(value, list):
            for nested in value:
                visit(nested)

    visit(payload)
    unique = list(dict.fromkeys(candidates))
    if len(unique) != 1:
        if not unique:
            raise AgentError("Upwork MCP must return exactly one eligible Freelancer account with org_uid and role.")
        raise AgentError("More than one Freelancer account is connected. Select one account before syncing.")
    return unique[0]


def validate_job_request(tool: str, arguments: dict[str, Any], account_role: str | None = None) -> None:
    """Allow only explicit read-only Upwork search and one-job detail requests."""

    if tool != "find_jobs" or not isinstance(arguments, dict):
        raise AgentError("Queue job did not contain an allowed find_jobs request.")
    action = arguments.get("action")
    if action not in {"search", "smart_search", "get"}:
        raise AgentError("Only read-only Upwork job search and get actions are allowed.")
    if not isinstance(arguments.get("org_uid"), str) or not arguments["org_uid"].strip():
        raise AgentError("Every find_jobs request must include the verified Upwork org_uid.")
    verified_role = account_role or arguments.get("role")
    if str(verified_role or "").casefold() != "freelancer":
        raise AgentError("The selected Upwork account must have the verified Freelancer role.")
    params = arguments.get("params") if isinstance(arguments.get("params"), dict) else {}
    if action == "get" and not (params.get("id") or params.get("job_id")):
        raise AgentError("A get request must include the exact Upwork job ID or URL.")


def _find_job_rows(value: Any) -> tuple[dict[str, Any], str, list[dict[str, Any]]] | None:
    """Locate the original jobs/results/items list without discarding response metadata."""
    if isinstance(value, dict):
        for key in ("jobs", "results", "items"):
            rows = value.get(key)
            if isinstance(rows, list) and all(isinstance(row, dict) for row in rows):
                return value, key, rows
        for key in ("structuredContent", "result", "data", "response"):
            nested = value.get(key)
            found = _find_job_rows(nested)
            if found:
                return found
    elif isinstance(value, list) and all(isinstance(row, dict) for row in value):
        return {"results": value}, "results", value
    return None


def _extract_detail_job(value: Any) -> dict[str, Any]:
    """Extract one actual job object from common Upwork MCP detail envelopes."""
    value = unwrap_mcp(value)
    if isinstance(value, list):
        if len(value) == 1 and isinstance(value[0], dict):
            return _extract_detail_job(value[0])
        raise JobReadError("The detail response did not contain exactly one job.")
    if not isinstance(value, dict):
        raise JobReadError("The detail response was not a job object.")
    for key in ("job", "posting", "marketplaceJobPosting", "jobPosting"):
        nested = value.get(key)
        if isinstance(nested, dict):
            return _extract_detail_job(nested)
    if value.get("id") or value.get("job_id") or value.get("upwork_job_id"):
        return value
    for key in ("data", "result", "details", "structuredContent"):
        nested = value.get(key)
        if isinstance(nested, (dict, list)):
            try:
                return _extract_detail_job(nested)
            except JobReadError:
                continue
    raise JobReadError("The detail response did not include a recognizable job ID.")


def _merge_job_detail(search_row: dict[str, Any], detail_row: dict[str, Any]) -> dict[str, Any]:
    """Merge detail values over search values while retaining fields absent from the detail response."""
    merged = dict(search_row)
    for key, value in detail_row.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge_job_detail(merged[key], value)
        elif value is not None and value != "":
            merged[key] = value
    return merged


def _has_full_description(record: dict[str, Any]) -> bool:
    description = record.get("description_clean") or record.get("full_description") or record.get("description")
    status = str(record.get("description_status") or "").casefold()
    return isinstance(description, str) and bool(description.strip()) and status == "full"


def _set_verified_full_description(record: dict[str, Any], description: str) -> dict[str, Any]:
    """Replace stale preview/truncation metadata only after a verified full body is available."""
    for flag in ("description_truncated", "is_description_truncated", "is_truncated", "truncated"):
        record.pop(flag, None)
    record.update({
        "description": description,
        "description_clean": description,
        "full_description": description,
        "description_status": "full",
    })
    return record


def enrich_search_results_with_details(
    client: httpx.Client,
    token: str,
    adapter: CodexMCPAdapter,
    org_uid: str,
    role: str,
    result_payload: Any,
    *,
    time_budget_seconds: float = 85.0,
    clock=time.monotonic,
) -> Any:
    """Fetch missing details independently within one total MCP-detail deadline.

    The budget covers per-job Upwork MCP detail calls, not the preceding local
    saved-description lookup; that lookup is required to avoid redundant calls.
    """
    if isinstance(result_payload, list):
        result_payload = {"results": result_payload}
    if not isinstance(result_payload, dict):
        return result_payload
    located = _find_job_rows(result_payload)
    if not located:
        return result_payload
    parent, rows_key, rows = located
    candidates = []
    for row_index, row in enumerate(rows):
        job_id = row.get("id") or row.get("job_id") or row.get("upwork_job_id")
        if not job_id:
            continue
        try:
            normalized = normalize_upwork_job(row)
            if normalized.get("description_status") == "full" and normalized.get("description_clean"):
                continue
        except JobReadError:
            pass
        candidates.append((row_index, str(job_id), row))

    if not candidates:
        return result_payload

    try:
        job_ids_query = quote(",".join(item[1] for item in candidates), safe=",")
        saved_rows = api_request(
            client, "GET",
            f"/api/v1/upwork-jobs?include_ignored=true&page_size=100&upwork_job_ids={job_ids_query}",
            token,
        )
        if not isinstance(saved_rows, list):
            raise AgentError("The local jobs database returned an unexpected response.")
    except Exception as exc:
        result_payload["detail_fetch_errors"] = [{
            "scope": "saved_description_lookup",
            "reason": f"Skipped detail calls because saved descriptions could not be checked: {str(exc)[:700]}",
        }]
        return result_payload

    saved_full_by_id = {
        str(saved.get("upwork_job_id")): saved
        for saved in saved_rows
        if isinstance(saved, dict) and saved.get("upwork_job_id") and _has_full_description(saved)
    }
    errors: list[dict[str, str]] = []
    # The shared deadline starts immediately before the first per-job detail call.
    # Saved full descriptions above are local DB results and are not MCP detail calls.
    deadline = clock() + max(0.0, float(time_budget_seconds))
    for row_index, job_id, search_row in candidates:
        if job_id in saved_full_by_id:
            saved_description = (
                saved_full_by_id[job_id].get("description_clean")
                or saved_full_by_id[job_id].get("full_description")
                or saved_full_by_id[job_id].get("description")
            )
            rows[row_index] = _set_verified_full_description(dict(search_row), saved_description)
            continue
        remaining = deadline - clock()
        if remaining <= 0:
            failure_reason = (
                f"Skipped because the overall {time_budget_seconds:g}-second "
                "job-detail fetch deadline was reached."
            )
            search_row["description_fetch_error"] = failure_reason
            errors.append({"job_id": job_id, "title": str(search_row.get("title") or "")[:200],
                           "reason": failure_reason})
            continue
        try:
            detail_args = {
                "action": "get",
                "org_uid": org_uid,
                "params": {"id": job_id},
            }
            validate_job_request("find_jobs", detail_args, role)
            original_timeout = getattr(adapter, "timeout", None)
            if isinstance(original_timeout, (int, float)):
                adapter.timeout = min(float(original_timeout), remaining)
            try:
                detail_result = adapter.call("find_jobs", detail_args)
            finally:
                if isinstance(original_timeout, (int, float)):
                    adapter.timeout = original_timeout
            if not detail_result.ok:
                raise AgentError(detail_result.error or "Upwork MCP detail request failed.")
            detail_payload = decode_mcp_response(detail_result.text)
            detail_row = _extract_detail_job(detail_payload)
            normalized_detail = normalize_upwork_job(detail_row)
            if normalized_detail.get("description_status") != "full" or not normalized_detail.get("description_clean"):
                raise AgentError("Upwork returned no complete original description for this job.")
            merged = _merge_job_detail(search_row, detail_row)
            rows[row_index] = _set_verified_full_description(
                merged, normalized_detail["description_clean"]
            )
        except Exception as exc:
            failure_reason = str(exc)[:700]
            search_row["description_fetch_error"] = failure_reason
            errors.append({
                "job_id": job_id,
                "title": str(search_row.get("title") or "")[:200],
                "reason": failure_reason,
            })
            continue

    parent[rows_key] = rows
    if errors:
        result_payload["detail_fetch_errors"] = errors
    return result_payload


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
    org_uid, account_role = resolve_freelancer_account(account_check.text)

    print("Upwork MCP OAuth verified for one Freelancer account. Waiting for user-requested search jobs. Press Ctrl+C to stop.")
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
            arguments = {**arguments, "org_uid": org_uid}
            validate_job_request(tool, arguments, account_role)
            result = adapter.call(tool, arguments)
            if not result.ok:
                api_request(
                    client, "PATCH", f"/api/v1/agent-jobs/{job_id}", token,
                    {"status": "failed", "error_message": (result.error or "Upwork MCP request failed.")[:1000]},
                )
                print(f"Upwork job request {job_id} failed: {result.error}")
                continue

            try:
                parsed = decode_mcp_response(result.text)
            except JobReadError:
                parsed = {"raw_text": result.text[:20000]}
            if isinstance(parsed, list):
                result_payload = {"results": parsed}
            elif isinstance(parsed, dict):
                result_payload = parsed
            else:
                result_payload = {"data": parsed}
            if tool == "find_jobs" and arguments.get("action") in {"search", "smart_search"}:
                result_payload = enrich_search_results_with_details(
                    client, token, adapter, org_uid, account_role, result_payload
                )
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
    parser.add_argument("--api-url", default=os.getenv("UPWORK_API_BASE_URL", "https://examora-ai-nowy.onrender.com"))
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
