"""Search API contract and Supabase JWT verification; no fabricated opportunities."""
from __future__ import annotations

import os
from functools import lru_cache
from typing import Any

import httpx
import jwt
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from jwt import PyJWKClient
from jwt.exceptions import InvalidTokenError

app = FastAPI(
    title="Upwork AI Assistant API",
    version="0.4.0",
    description="Human-led workflow API. External opportunity providers are connected separately.",
)

_default_origins = "http://localhost:5173,http://127.0.0.1:5173"
_allowed_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ALLOWED_ORIGINS", _default_origins).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

_bearer = HTTPBearer(auto_error=False)


@lru_cache(maxsize=4)
def _jwks_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url, cache_keys=True)


def verify_access_token(token: str) -> dict[str, Any]:
    """Verify a Supabase asymmetric JWT using the project's published JWKS."""
    project_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    if not project_url:
        raise HTTPException(
            status_code=503,
            detail={"code": "auth_not_configured", "message": "Supabase server configuration is missing."},
        )
    try:
        signing_key = _jwks_client(f"{project_url}/auth/v1/.well-known/jwks.json").get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256", "RS256"],
            audience="authenticated",
            issuer=f"{project_url}/auth/v1",
            options={"require": ["exp", "sub", "iss", "aud"]},
        )
        if not isinstance(claims.get("sub"), str) or not claims["sub"]:
            raise InvalidTokenError("Missing subject")
        return claims
    except HTTPException:
        raise
    except Exception as exc:
        # Do not disclose token contents, signing details, or provider internals.
        raise HTTPException(
            status_code=401,
            detail={"code": "invalid_access_token", "message": "The access token is invalid or expired."},
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict[str, Any]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail={"code": "missing_access_token", "message": "A Supabase access token is required."},
            headers={"WWW-Authenticate": "Bearer"},
        )
    return verify_access_token(credentials.credentials)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Report API availability separately from external data-source availability."""
    return {
        "status": "ok",
        "service": "upwork-ai-assistant-api",
        "opportunity_source": "not_connected",
    }


@app.get("/api/v1/me")
def current_user(claims: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Return minimal identity details only after validating the Supabase JWT."""
    return {
        "user_id": claims["sub"],
        "email": claims.get("email"),
        "role": claims.get("role"),
    }



def _supabase_rest_request(method: str, path: str, token: str, *, params: dict | None = None, json_body: dict | None = None, prefer: str | None = None) -> Any:
    """Call Supabase PostgREST as the signed-in user so database RLS remains authoritative."""
    project_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    publishable_key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
    if not project_url or not publishable_key:
        raise HTTPException(
            status_code=503,
            detail={"code": "database_not_configured", "message": "Supabase server connection settings are missing."},
        )
    headers = {
        "apikey": publishable_key,
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    try:
        response = httpx.request(
            method,
            f"{project_url}/rest/v1/{path}",
            headers=headers,
            params=params,
            json=json_body,
            timeout=10.0,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail={"code": "database_unavailable", "message": "Could not reach the Supabase database."},
        ) from exc
    if response.status_code in (401, 403):
        raise HTTPException(
            status_code=403,
            detail={"code": "database_access_denied", "message": "Supabase denied this user-scoped database operation."},
        )
    if response.status_code >= 400:
        raise HTTPException(
            status_code=502,
            detail={"code": "database_request_failed", "message": "The Supabase database request failed."},
        )
    if response.status_code == 204 or not response.content:
        return None
    return response.json()


class SavedSearchCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    filters: dict[str, Any] = Field(default_factory=dict)


def _access_token(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail={"code": "missing_access_token", "message": "A Supabase access token is required."},
            headers={"WWW-Authenticate": "Bearer"},
        )
    return credentials.credentials


@app.get("/api/v1/saved-searches")
def get_saved_searches(
    token: str = Depends(_access_token),
    claims: dict[str, Any] = Depends(get_current_user),
) -> Any:
    """List only the signed-in user's searches; Supabase RLS is enforced on the forwarded JWT."""
    return _supabase_rest_request(
        "GET",
        "saved_searches",
        token,
        params={
            "select": "id,name,filters,created_at,updated_at",
            "order": "updated_at.desc",
            "user_id": f"eq.{claims['sub']}",
        },
    )


@app.post("/api/v1/saved-searches", status_code=201)
def create_saved_search(
    payload: SavedSearchCreate,
    token: str = Depends(_access_token),
    claims: dict[str, Any] = Depends(get_current_user),
) -> Any:
    """Create a saved search owned by the verified user, never by a client-supplied user_id."""
    return _supabase_rest_request(
        "POST",
        "saved_searches",
        token,
        params={"select": "id,name,filters,created_at,updated_at"},
        json_body={"user_id": claims["sub"], "name": payload.name.strip(), "filters": payload.filters},
        prefer="return=representation",
    )


@app.delete("/api/v1/saved-searches/{search_id}", status_code=204)
def remove_saved_search(
    search_id: str,
    token: str = Depends(_access_token),
    claims: dict[str, Any] = Depends(get_current_user),
) -> None:
    """Delete only a row owned by the verified user; RLS independently checks ownership."""
    _supabase_rest_request(
        "DELETE",
        "saved_searches",
        token,
        params={"id": f"eq.{search_id}", "user_id": f"eq.{claims['sub']}"},
        prefer="return=minimal",
    )



class AgentDeviceCreate(BaseModel):
    device_name: str = Field(min_length=1, max_length=120)


class AgentSyncStart(BaseModel):
    device_id: str


class AgentSyncFinish(BaseModel):
    status: str = Field(pattern="^(completed|failed|cancelled)$")
    records_received: int = Field(default=0, ge=0)
    message: str | None = Field(default=None, max_length=1000)


@app.get("/api/v1/agent-devices")
def list_agent_devices(
    token: str = Depends(_access_token),
    claims: dict[str, Any] = Depends(get_current_user),
) -> Any:
    """List the signed-in user's registered Windows agents."""
    return _supabase_rest_request(
        "GET", "agent_devices", token,
        params={
            "select": "id,device_name,last_seen_at,revoked_at,created_at",
            "user_id": f"eq.{claims['sub']}",
            "order": "created_at.desc",
        },
    )


@app.post("/api/v1/agent-devices", status_code=201)
def register_agent_device(
    payload: AgentDeviceCreate,
    token: str = Depends(_access_token),
    claims: dict[str, Any] = Depends(get_current_user),
) -> Any:
    """Register a device under the verified account; no machine secret is stored."""
    return _supabase_rest_request(
        "POST", "agent_devices", token,
        params={"select": "id,device_name,created_at"},
        json_body={"user_id": claims["sub"], "device_name": payload.device_name.strip()},
        prefer="return=representation",
    )


@app.post("/api/v1/agent-devices/{device_id}/heartbeat")
def heartbeat_agent_device(
    device_id: str,
    token: str = Depends(_access_token),
    claims: dict[str, Any] = Depends(get_current_user),
) -> Any:
    """Refresh last_seen_at only for an active device owned by the authenticated user."""
    from datetime import datetime, timezone
    return _supabase_rest_request(
        "PATCH", "agent_devices", token,
        params={
            "id": f"eq.{device_id}",
            "user_id": f"eq.{claims['sub']}",
            "revoked_at": "is.null",
            "select": "id,last_seen_at",
        },
        json_body={"last_seen_at": datetime.now(timezone.utc).isoformat()},
        prefer="return=representation",
    )


@app.delete("/api/v1/agent-devices/{device_id}", status_code=204)
def revoke_agent_device(
    device_id: str,
    token: str = Depends(_access_token),
    claims: dict[str, Any] = Depends(get_current_user),
) -> None:
    """Soft-revoke an owned device; existing user access tokens remain user-controlled."""
    from datetime import datetime, timezone
    _supabase_rest_request(
        "PATCH", "agent_devices", token,
        params={"id": f"eq.{device_id}", "user_id": f"eq.{claims['sub']}", "revoked_at": "is.null"},
        json_body={"revoked_at": datetime.now(timezone.utc).isoformat()},
        prefer="return=minimal",
    )


@app.post("/api/v1/agent-sync-runs", status_code=201)
def start_agent_sync(
    payload: AgentSyncStart,
    token: str = Depends(_access_token),
    claims: dict[str, Any] = Depends(get_current_user),
) -> Any:
    """Start a sync record only for an active device belonging to this user."""
    devices = _supabase_rest_request(
        "GET", "agent_devices", token,
        params={
            "select": "id",
            "id": f"eq.{payload.device_id}",
            "user_id": f"eq.{claims['sub']}",
            "revoked_at": "is.null",
            "limit": "1",
        },
    )
    if not devices:
        raise HTTPException(
            status_code=404,
            detail={"code": "agent_device_not_found", "message": "No active device with this ID belongs to the signed-in user."},
        )
    return _supabase_rest_request(
        "POST", "agent_sync_runs", token,
        params={"select": "id,device_id,status,records_received,started_at"},
        json_body={"user_id": claims["sub"], "device_id": payload.device_id, "status": "running"},
        prefer="return=representation",
    )


@app.patch("/api/v1/agent-sync-runs/{run_id}")
def finish_agent_sync(
    run_id: str,
    payload: AgentSyncFinish,
    token: str = Depends(_access_token),
    claims: dict[str, Any] = Depends(get_current_user),
) -> Any:
    """Finish only the signed-in user's sync run; no opportunity payloads are accepted here."""
    from datetime import datetime, timezone
    return _supabase_rest_request(
        "PATCH", "agent_sync_runs", token,
        params={
            "id": f"eq.{run_id}",
            "user_id": f"eq.{claims['sub']}",
            "status": "eq.running",
            "select": "id,status,records_received,finished_at,message",
        },
        json_body={
            "status": payload.status,
            "records_received": payload.records_received,
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "message": payload.message,
        },
        prefer="return=representation",
    )



class LocalOpportunityInput(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    description: str = Field(default="", max_length=30000)
    original_payload: dict[str, Any] = Field(default_factory=dict)


class LocalOpportunityBatch(BaseModel):
    records: list[LocalOpportunityInput] = Field(min_length=1, max_length=50)


@app.get("/api/v1/my-opportunities")
def get_my_opportunities(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    token: str = Depends(_access_token),
    claims: dict[str, Any] = Depends(get_current_user),
) -> Any:
    """Return only records manually entered by the signed-in user."""
    return _supabase_rest_request(
        "GET", "opportunities", token,
        params={
            "select": "id,source_type,external_id,title,description,original_payload,fetched_at,created_at",
            "user_id": f"eq.{claims['sub']}",
            "source_type": "eq.user_local",
            "order": "created_at.desc",
            "limit": str(page_size),
            "offset": str((page - 1) * page_size),
        },
    )


@app.post("/api/v1/my-opportunities/import", status_code=201)
def import_local_opportunities(
    payload: LocalOpportunityBatch,
    token: str = Depends(_access_token),
    claims: dict[str, Any] = Depends(get_current_user),
) -> Any:
    """Import explicitly user-provided records; never label them as live Upwork data."""
    records = []
    for item in payload.records:
        records.append({
            "user_id": claims["sub"],
            "source_type": "user_local",
            "title": item.title.strip(),
            "description": item.description,
            "original_payload": item.original_payload,
        })
    return _supabase_rest_request(
        "POST", "opportunities", token,
        params={"select": "id,source_type,title,created_at"},
        json_body=records,
        prefer="return=representation",
    )


@app.get("/api/v1/opportunities")
def list_opportunities(
    q: str | None = Query(default=None, max_length=200),
    payment_type: str | None = Query(default=None, pattern="^(hourly|fixed)$"),
    experience_level: str | None = Query(default=None, pattern="^(entry|intermediate|expert)$"),
    min_budget: float | None = Query(default=None, ge=0),
    max_budget: float | None = Query(default=None, ge=0),
    skills: str | None = Query(default=None, max_length=500),
    posted_within_days: int | None = Query(default=None, ge=1, le=365),
    project_duration: str | None = Query(default=None, pattern="^(less_than_month|one_to_three_months|three_to_six_months|more_than_six_months)$"),
    hours_per_week: str | None = Query(default=None, pattern="^(less_than_30|30_plus|not_sure)$"),
    client_country: str | None = Query(default=None, max_length=100),
    client_payment_verified: bool | None = None,
    min_client_hire_rate: float | None = Query(default=None, ge=0, le=100),
    min_client_spend: float | None = Query(default=None, ge=0),
    max_proposals: int | None = Query(default=None, ge=0),
    contract_to_hire: bool | None = None,
    sort_by: str = Query(default="newest", pattern="^(newest|budget_high|budget_low|client_spend|best_match)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> dict:
    """Validate and accept a comprehensive search request.

    The actual Upwork source/provider is not connected to this web service yet.
    Returning a clear 503 is intentional: no sample, mock, or seeded jobs are
    ever returned as a substitute for live source data.
    """
    if min_budget is not None and max_budget is not None and min_budget > max_budget:
        raise HTTPException(status_code=422, detail="min_budget cannot exceed max_budget")
    return _source_unavailable()


def _source_unavailable() -> dict:
    raise HTTPException(
        status_code=503,
        detail={
            "code": "opportunity_source_not_connected",
            "message": "No verified Upwork data source is connected. No sample or mock jobs are shown.",
            "source": "unavailable",
        },
    )
