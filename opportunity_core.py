"""Local, source-aware data helpers for profile drafts and opportunity evaluation."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROFILE_FIELDS = {
    "headline": "", "overview": "", "skills": [], "work_history": [],
    "certifications": [], "education": [], "portfolio": [], "project_catalog": [],
}


def load_profile(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return {**PROFILE_FIELDS, **(value if isinstance(value, dict) else {})}
    except (OSError, json.JSONDecodeError):
        return dict(PROFILE_FIELDS)


def save_profile(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")




def classify_job_source(job: dict[str, Any], known_live_ids: set[str]) -> tuple[str, str | None]:
    """Accept a live ID only when it was fetched in this app session."""
    if not isinstance(job, dict):
        raise ValueError("Expected one job object")
    source = str(job.get("source", "")).strip().casefold()
    if source in {"sample", "demo", "mock", "seed", "fixture"}:
        raise ValueError("Sample/demo data cannot be evaluated in the production app.")
    job_id = job.get("id") or job.get("job_id")
    if job_id is not None:
        key = str(job_id)
        if key not in known_live_ids:
            raise ValueError("This job ID was not fetched by live Upwork search in the current session.")
        return "upwork_live", key
    if source in {"local", "user"}:
        return "user_local", None
    raise ValueError("Use a verified live search result or explicitly mark user-entered data with source='local'.")

def evaluate_opportunity(job: dict[str, Any], team: list[dict[str, Any]], costs: dict[str, float] | None = None) -> dict[str, Any]:
    """Conservative deterministic gate. Missing evidence never counts as coverage."""
    costs = costs or {}
    required = {str(s).casefold() for s in job.get("required_skills", []) if s}
    covered: set[str] = set()
    available = [m for m in team if m.get("available") is True]
    for member in available:
        for skill in member.get("skills", []):
            name = skill.get("name", "") if isinstance(skill, dict) else str(skill)
            if name and isinstance(skill, dict) and skill.get("status") == "proven":
                covered.add(name.casefold())
    gaps = sorted(required - covered)
    budget = job.get("budget")
    if isinstance(job.get("execution_cost"), (int, float)):
        cost = float(job["execution_cost"])
    elif costs and available:
        member_ids = [m.get("id") for m in available]
        # Never treat a missing member cost as zero; incomplete cost inputs
        # make profit unavailable rather than artificially optimistic.
        if all(member_id is not None and isinstance(costs.get(member_id), (int, float))
               and costs.get(member_id) >= 0 for member_id in member_ids):
            cost = sum(float(costs[member_id]) for member_id in member_ids)
        else:
            cost = None
    else:
        cost = None
    platform_fee = float(job["platform_fee"]) if isinstance(job.get("platform_fee"), (int, float)) else None
    profit = (float(budget) - cost - platform_fee) if isinstance(budget, (int, float)) and cost is not None and platform_fee is not None else None
    if gaps:
        status = "not_feasible"
    elif job.get("requirements_complete") is not True or profit is None:
        status = "conditional"
    elif profit < 0:
        status = "not_feasible"
    else:
        status = "feasible"
    return {"status": status, "coverage_verified": not gaps and job.get("requirements_complete") is True,
            "uncovered_requirements": gaps, "available_members": [m.get("id") for m in available],
            "estimated_cost": cost, "platform_fee": platform_fee, "expected_profit": profit,
            "note": "100% means requirements verification is complete; it is not a delivery guarantee."}


class OpportunityStore:
    """Persistent dedupe ledger; records IDs and decisions without credentials."""
    def __init__(self, path: Path):
        self.path = path
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {"jobs": {}, "criteria_history": [], "learning_events": []}
        self.data = {"jobs": data.get("jobs", {}), "criteria_history": data.get("criteria_history", []),
                     "learning_events": data.get("learning_events", [])}

    def record(self, job_id: str, decision: dict[str, Any]) -> bool:
        if job_id in self.data["jobs"]:
            return False
        self.data["jobs"][job_id] = decision
        self.save()
        return True

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")

    def record_outcome(self, event: dict[str, Any]) -> None:
        """Persist a user-attested real outcome; reject events without provenance."""
        if not isinstance(event, dict):
            raise ValueError("A learning outcome must be a JSON object")
        if not event.get("job_id") or not event.get("source_reference") or not event.get("outcome"):
            raise ValueError("A job_id, documented source_reference, and outcome are required")
        # A user-provided reference is provenance metadata, not independent verification.
        event = {**event, "recorded_at": datetime.now(timezone.utc).isoformat(),
                 "user_attested": True, "verified_source": False}
        self.data["learning_events"].append(event)
        self.save()

    def record_criteria(self, criteria: dict[str, Any], note: str) -> None:
        self.data["criteria_history"].append({"criteria": criteria, "note": note,
                                               "recorded_at": datetime.now(timezone.utc).isoformat()})
        self.save()
