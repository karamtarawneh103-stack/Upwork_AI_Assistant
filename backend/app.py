"""Minimal web API foundation; live Upwork data is intentionally not fabricated."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Upwork AI Assistant API",
    version="0.1.0",
    description="Web API foundation for the human-led Upwork workflow.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Report API availability separately from external data-source availability."""
    return {
        "status": "ok",
        "service": "upwork-ai-assistant-api",
        "opportunity_source": "not_connected",
    }


@app.get("/api/v1/opportunities")
def list_opportunities(
    q: str | None = Query(default=None, max_length=200),
    payment_type: str | None = Query(default=None, pattern="^(hourly|fixed)$"),
    experience_level: str | None = Query(default=None, max_length=40),
    min_budget: float | None = Query(default=None, ge=0),
    max_budget: float | None = Query(default=None, ge=0),
    skills: str | None = Query(default=None, max_length=500),
    posted_within_days: int | None = Query(default=None, ge=1, le=365),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> dict:
    """Expose the agreed search contract without inventing or substituting job records.

    A future authenticated data provider will supply verified live or explicitly
    user-entered records. Until then, fail clearly instead of returning demo data.
    """
    if min_budget is not None and max_budget is not None and min_budget > max_budget:
        raise HTTPException(status_code=422, detail="min_budget cannot exceed max_budget")
    raise HTTPException(
        status_code=503,
        detail={
            "code": "opportunity_source_not_connected",
            "message": "No verified Upwork data source is connected. No sample or mock jobs are shown.",
            "source": "unavailable",
        },
    )
