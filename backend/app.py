"""Search API contract and Supabase JWT verification; no fabricated opportunities."""
from __future__ import annotations

import os
from functools import lru_cache
from typing import Any

import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from jwt.exceptions import InvalidTokenError

app = FastAPI(
    title="Upwork AI Assistant API",
    version="0.3.0",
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
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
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


@app.get("/api/v1/opportunities")
def list_opportunities() -> dict:
    """No live Upwork source is connected; never return sample or mock jobs."""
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
