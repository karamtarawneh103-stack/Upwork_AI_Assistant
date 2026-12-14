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


def evaluate_opportunity(job: dict[str, Any], team: list[dict[str, Any]], costs: dict[str, float] | None = None) -> dict[str, Any]:
    """Conservative deterministic gate. Missing evidence never counts as coverage."""
    costs = costs or {}
    required = {str(s).casefold() for s in job.get("required_skills", []) if s}
    covered: set[str] = set()
    available = [m for m in team if m.get("available") is True]
    for member in available:
        for skill in member.get("skills", []):
            name = skill.get("name", "") if isinstance(skill, dict) else str(skill)
            if name and (not isinstance(skill, dict) or skill.get("status") == "proven"):
                covered.add(name.casefold())
    gaps = sorted(required - covered)
    budget = job.get("budget")
    if isinstance(job.get("execution_cost"), (int, float)):
        cost = float(job["execution_cost"])
    elif costs:
        cost = sum(float(costs.get(m.get("id", ""), 0) or 0) for m in available)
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
        if not event.get("source_reference") or not event.get("outcome"):
            raise ValueError("A documented source_reference and outcome are required")
        event = {**event, "recorded_at": datetime.now(timezone.utc).isoformat(), "verified_source": True}
        self.data["learning_events"].append(event)
        self.save()

    def record_criteria(self, criteria: dict[str, Any], note: str) -> None:
        self.data["criteria_history"].append({"criteria": criteria, "note": note,
                                               "recorded_at": datetime.now(timezone.utc).isoformat()})
        self.save()
