"""Search API contract; never substitutes invented opportunity records."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Upwork AI Assistant API",
    version="0.2.0",
    description="Human-led workflow API. External opportunity providers are connected separately.",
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
