"""Parsing and page-state helpers for read-only Upwork MCP job search."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any


class JobReadError(RuntimeError):
    pass


def _parse_json_candidate(candidate: str) -> Any:
    """Parse plain JSON or JSON text escaped as a string, without repairing truncation."""
    current = candidate.strip()
    # Let decode_mcp_response strip a Codex/agent preface before attempting
    # escape-layer decoding; wrapping prose plus JSON can mask the real object.
    if current and current[0] not in '{["':
        raise JobReadError("The response contains a non-JSON preface.")
    last_error: Exception | None = None
    # Each pass either parses a JSON value or decodes exactly one string-escaping
    # layer. Wrapping preserves escaped quotes inside descriptions, unlike a
    # global backslash/quote replacement.
    for _ in range(4):
        try:
            value = json.loads(current)
        except json.JSONDecodeError as exc:
            last_error = exc
            try:
                # First decode the whole candidate as a JSON string. This
                # preserves escaped quotes and newlines inside descriptions.
                wrapped = '"' + current.replace("\r", r"\r").replace("\n", r"\n") + '"'
                current = json.loads(wrapped)
                continue
            except (json.JSONDecodeError, TypeError) as nested_exc:
                last_error = nested_exc
            # Some MCP/Codex versions double-escape structural quotes without
            # wrapping the document as a JSON string. Remove one layer at a time.
            doubled_quote = "\\\\" + '"'
            if doubled_quote in current:
                current = current.replace(doubled_quote, "\\" + '"')
                continue
            break
        if isinstance(value, str):
            current = value
            continue
        return value
    raise JobReadError(
        f"Malformed or truncated JSON response; refusing partial job data ({last_error})."
    )

def decode_mcp_response(text: str) -> Any:
    """Decode JSON returned directly or inside common MCP/Codex envelopes."""
    raw = (text or "").strip()
    if not raw:
        raise JobReadError("The MCP response was empty.")
    candidate = raw
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", candidate, flags=re.I | re.S)
    if fenced:
        candidate = fenced.group(1).strip()

    try:
        value = _parse_json_candidate(candidate)
    except JobReadError:
        # Codex may prepend explanatory prose. Locate the first JSON object/array,
        # then require that the complete balanced value parses successfully.
        start = next((i for i, char in enumerate(candidate) if char in "[{"), None)
        if start is None:
            raise JobReadError(f"Unexpected non-JSON response: {raw[:1200]}")
        value = _parse_json_candidate(candidate[start:])
    return unwrap_mcp(value)


def unwrap_mcp(value: Any) -> Any:
    """Unwrap MCP content/structured result wrappers, preserving backend errors."""
    for _ in range(6):
        if isinstance(value, dict):
            if value.get("isError") is True or str(value.get("status", "")).lower() in {"error", "failed"}:
                message = value.get("error") or value.get("message") or value.get("content") or value
                raise JobReadError(f"Upwork MCP error: {message}")
            if isinstance(value.get("error"), (str, dict)) and not value.get("jobs"):
                raise JobReadError(f"Upwork MCP error: {value['error']}")
            for key in ("structuredContent", "structured_content", "result", "data"):
                nested = value.get(key)
                if isinstance(nested, (dict, list)):
                    # Codex JSONL may expose an empty structured_content object
                    # alongside the authoritative text content; prefer text then.
                    if nested or not isinstance(value.get("content"), list):
                        value = nested
                        break
                if isinstance(nested, str):
                    try: value = json.loads(nested); break
                    except json.JSONDecodeError: pass
            else:
                content = value.get("content")
                if isinstance(content, list):
                    text_parts = [part.get("text", "") for part in content if isinstance(part, dict) and part.get("type") == "text"]
                    if text_parts:
                        joined = "\n".join(text_parts)
                        try: value = json.loads(joined); break
                        except json.JSONDecodeError: raise JobReadError(f"MCP returned text rather than job JSON: {joined[:1200]}")
                return value
        elif isinstance(value, list):
            return value
        else:
            raise JobReadError(f"Unexpected MCP response type: {type(value).__name__}")
    return value


def extract_job_page(value: Any) -> dict[str, Any]:
    value = unwrap_mcp(value)
    if isinstance(value, list):
        jobs = value
        meta: dict[str, Any] = {}
    elif isinstance(value, dict):
        jobs = value.get("jobs")
        if jobs is None:
            jobs = value.get("results") or value.get("items")
        if jobs is None:
            raise JobReadError(f"MCP response did not contain a jobs list. Keys returned: {', '.join(map(str, value.keys()))[:500]}")
        if not isinstance(jobs, list):
            raise JobReadError("MCP response had a jobs field, but it was not a list.")
        meta = value
    else:
        raise JobReadError(f"MCP returned unsupported job list type: {type(value).__name__}")
    valid = [job for job in jobs if isinstance(job, dict)]
    if len(valid) != len(jobs):
        raise JobReadError("MCP returned one or more job rows in an unexpected format.")
    page_info = meta.get("pageInfo") if isinstance(meta.get("pageInfo"), dict) else {}
    cursor = meta.get("next_cursor") or page_info.get("endCursor")
    has_more = bool(meta.get("hasMore", page_info.get("hasNextPage", False)))
    return {"jobs": valid, "next_cursor": cursor, "has_more": has_more, "raw": meta}


@dataclass
class JobSearchSession:
    action: str
    params: dict[str, Any]
    pages: list[dict[str, Any]] = field(default_factory=list)
    current_index: int = -1
    seen_ids: set[str] = field(default_factory=set)

    @property
    def current(self) -> dict[str, Any] | None:
        return self.pages[self.current_index] if 0 <= self.current_index < len(self.pages) else None

    @property
    def can_previous(self) -> bool:
        return self.current_index > 0

    @property
    def can_next(self) -> bool:
        return bool(self.current and self.current.get("has_more") and self.current.get("next_cursor"))

    def cursor_for_next(self) -> str | None:
        return self.current.get("next_cursor") if self.can_next and self.current else None

    def add_page(self, page: dict[str, Any], cursor_used: str | None = None) -> dict[str, Any]:
        unique = []
        for job in page["jobs"]:
            job_id = job.get("id") or job.get("job_id")
            if job_id is None:
                raise JobReadError("A job result did not include its ID; safe deduplication is not possible.")
            key = str(job_id)
            if key not in self.seen_ids:
                self.seen_ids.add(key)
                unique.append(job)
        stored = {**page, "jobs": unique, "cursor_used": cursor_used}
        if self.current_index < len(self.pages) - 1:
            self.pages = self.pages[:self.current_index + 1]
        self.pages.append(stored)
        self.current_index = len(self.pages) - 1
        return stored

    def previous(self) -> dict[str, Any] | None:
        if not self.can_previous: return None
        self.current_index -= 1
        return self.current

    def cached_next(self) -> dict[str, Any] | None:
        if self.current_index + 1 >= len(self.pages): return None
        self.current_index += 1
        return self.current


# Canonical Upwork record normalization. This layer accepts only source fields;
# it never derives a full description from snippets, previews or summaries.
from datetime import datetime, timezone
from html import unescape


def _first_value(mapping: Any, paths: tuple[str, ...]) -> Any:
    for path in paths:
        value: Any = mapping
        for part in path.split("."):
            value = value.get(part) if isinstance(value, dict) else None
        if value not in (None, ""):
            return value
    return None


def _clean_description(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    value = unescape(value)
    value = re.sub(r"<untrusted_participant_content\b[^>]*>", "", value, flags=re.I)
    value = re.sub(r"</untrusted_participant_content\s*>", "", value, flags=re.I)
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _iso_timestamp(value: Any) -> str | None:
    if value in (None, ""):
        return None
    try:
        if isinstance(value, (int, float)):
            stamp = float(value)
            if stamp > 10_000_000_000:
                stamp /= 1000
            return datetime.fromtimestamp(stamp, tz=timezone.utc).isoformat()
        raw = str(value).strip()
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"-?\d+(?:[,.]\d+)?", str(value).replace(",", ""))
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


def _proposal_range(job: dict[str, Any]) -> tuple[int | None, int | None, str | None]:
    exact_raw = _first_value(job, ("proposal_count", "proposals_count", "proposalsCount", "proposals"))
    exact = _number(exact_raw) if isinstance(exact_raw, (int, float)) or (
        isinstance(exact_raw, str) and re.fullmatch(r"\s*\d+\s*", exact_raw)) else None
    tier = _first_value(job, ("proposals_tier", "proposals_label", "proposal_range"))
    if exact is not None:
        count = max(0, int(exact))
        return count, count, f"{count} عرضاً"
    if not isinstance(tier, str):
        return None, None, None
    label = tier.strip()
    normalized = label.casefold()
    ranges = (
        (r"(?:fewer than|less than)\s*5|أقل من\s*5", 0, 4),
        (r"5\s*(?:to|-)\s*10", 5, 10),
        (r"10\s*(?:to|-)\s*15", 10, 15),
        (r"15\s*(?:to|-)\s*20", 15, 20),
        (r"20\s*(?:to|-)\s*50", 20, 50),
        (r"50\s*\+|50 plus|50 or more", 50, None),
    )
    for pattern, low, high in ranges:
        if re.search(pattern, normalized, re.I):
            arabic = f"أكثر من {low - 1} عرضاً" if high is None else f"{low}–{high} عرضاً"
            return low, high, arabic
    return None, None, label


def _opportunity_score(published_at: str | None, proposals_min: int | None,
                       client_verified: bool | None, client_rating: float | None) -> int:
    score = 0
    if published_at:
        try:
            age_hours = max(0.0, (datetime.now(timezone.utc) -
                datetime.fromisoformat(published_at.replace("Z", "+00:00"))).total_seconds() / 3600)
            score += 40 if age_hours <= 1 else 30 if age_hours <= 24 else 20 if age_hours <= 72 else 10 if age_hours <= 168 else 0
        except ValueError:
            pass
    if proposals_min is not None:
        score += 30 if proposals_min < 5 else 24 if proposals_min < 10 else 18 if proposals_min < 20 else 10 if proposals_min < 50 else 0
    if client_verified is True:
        score += 15
    if client_rating is not None:
        score += round(max(0.0, min(5.0, client_rating)) / 5 * 15)
    return max(0, min(100, int(score)))


def normalize_upwork_job(job: dict[str, Any], fetched_at: str | None = None) -> dict[str, Any]:
    """Convert one actual Upwork MCP job into the canonical DB payload."""
    if not isinstance(job, dict):
        raise JobReadError("An Upwork job must be an object.")
    original_job = job
    nested_posting = _first_value(job, (
        "marketplaceJobPosting", "data.marketplaceJobPosting",
        "jobPosting", "data.jobPosting", "job", "data.job",
    ))
    if isinstance(nested_posting, dict):
        job = {**job, **nested_posting}
    job_id = _first_value(job, ("upwork_job_id", "id", "job_id", "jobId", "external_job_id"))
    title = _first_value(job, ("title", "job_title"))
    if job_id in (None, "") or not isinstance(title, str) or not title.strip():
        raise JobReadError("Upwork job is missing its stable ID or title.")
    full_description_value = _first_value(job, (
        "full_description", "details.full_description",
        "marketplaceJobPosting.full_description", "data.marketplaceJobPosting.full_description",
    ))
    description_value = full_description_value or _first_value(job, (
        "description", "description_text", "content.description", "job_description",
        "details.description", "details.content.description",
        "marketplaceJobPosting.content.description", "data.marketplaceJobPosting.content.description",
        "result_payload.data.marketplaceJobPosting.content.description",
    ))
    description = _clean_description(description_value)
    # Never persist or analyze a preview that the source marks as truncated.
    snippet = _clean_description(_first_value(job, ("description_snippet", "snippet", "search_preview")))
    status_hint = str(_first_value(job, ("description_status", "description_state")) or "").casefold()
    truncated_flag = _first_value(job, ("description_truncated", "is_description_truncated", "is_truncated", "truncated"))
    incomplete = truncated_flag is True or status_hint in {"incomplete", "truncated", "partial"}
    if not full_description_value and snippet and description and snippet == description:
        incomplete = True
    if incomplete:
        description = ""
    description_status = "full" if description else ("incomplete" if incomplete or snippet else "missing")
    client = job.get("client") if isinstance(job.get("client"), dict) else {}
    client_verified_raw = _first_value(client, ("payment_verified", "is_payment_verified", "verified"))
    verification = str(_first_value(client, ("verification_status", "payment_verification_status")) or "").casefold()
    client_verified = client_verified_raw if isinstance(client_verified_raw, bool) else (
        False if "unverified" in verification else True if "verified" in verification else None)
    proposals_min, proposals_max, proposals_label = _proposal_range(job)
    budget_type_raw = str(_first_value(job, ("budget_type", "job_type", "type")) or "").casefold()
    budget_type = "hourly" if "hour" in budget_type_raw else "fixed" if "fixed" in budget_type_raw else None
    budget = job.get("budget") if isinstance(job.get("budget"), dict) else {}
    budget_min = _number(_first_value(job, ("budget_min", "rate_min", "budget.min", "budget.minimum", "budget.amount")))
    budget_max = _number(_first_value(job, ("budget_max", "rate_max", "budget.max", "budget.maximum", "budget.amount")))
    published_at = _iso_timestamp(_first_value(job, ("published_at", "published_date", "created_at", "created_date", "posted_at")))
    fetched = _iso_timestamp(fetched_at) or datetime.now(timezone.utc).isoformat()
    rating = _number(_first_value(client, ("rating", "score")))
    reviews = _number(_first_value(client, ("total_reviews", "reviews_count", "review_count")))
    country = _first_value(client, ("country", "country_name", "location.country"))
    return {
        "upwork_job_id": str(job_id).strip(),
        "title": title.strip(),
        "description_clean": description,
        "description_status": description_status,
        "published_at": published_at,
        "fetched_at": fetched,
        "budget_type": budget_type,
        "budget_min": budget_min,
        "budget_max": budget_max,
        "proposals_min": proposals_min,
        "proposals_max": proposals_max,
        "proposals_label": proposals_label,
        "last_synced_at": fetched,
        "client_verified": client_verified,
        "client_rating": rating,
        "client_reviews_count": int(reviews) if reviews is not None else None,
        "client_country": str(country).strip() if country else None,
        "opportunity_score": _opportunity_score(published_at, proposals_min, client_verified, rating),
        "source_payload": original_job,
    }


def normalize_upwork_jobs(payload: Any) -> list[dict[str, Any]]:
    """Extract real jobs from search/get MCP envelopes and normalize without inventing rows."""
    value = unwrap_mcp(payload)
    if isinstance(value, dict):
        for key in ("jobs", "results", "items"):
            rows = value.get(key)
            if isinstance(rows, list):
                return [normalize_upwork_job(row) for row in rows if isinstance(row, dict)]
        for key in ("job", "data", "result", "posting"):
            nested = value.get(key)
            if isinstance(nested, dict):
                try:
                    return [normalize_upwork_job(nested)]
                except JobReadError:
                    continue
        return [normalize_upwork_job(value)]
    if isinstance(value, list):
        return [normalize_upwork_job(row) for row in value if isinstance(row, dict)]
    raise JobReadError("Upwork MCP did not return a job object or jobs list.")


def enrich_search_payload_with_full_descriptions(payload: Any, adapter: Any) -> Any:
    """Fetch missing original descriptions from Upwork without promoting snippets."""
    if isinstance(payload, list):
        rows = payload
        parent = None
    elif isinstance(payload, dict):
        rows_key = next((key for key in ("jobs", "results", "items")
                         if isinstance(payload.get(key), list)), None)
        if rows_key is None:
            return payload
        rows = payload[rows_key]
        parent = payload
    else:
        return payload

    errors: list[dict[str, str]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        job_id = row.get("id") or row.get("job_id") or row.get("upwork_job_id")
        if not job_id:
            row["description_fetch_error"] = "Upwork search result did not include a job ID."
            continue
        try:
            try:
                current = normalize_upwork_job(row)
                if current.get("description_status") == "full" and current.get("description_clean"):
                    continue
            except JobReadError:
                pass
            detail_result = adapter.call("find_jobs", {
                "action": "get",
                "params": {"id": str(job_id)},
            })
            if not getattr(detail_result, "ok", False):
                raise JobReadError(getattr(detail_result, "error", "") or "Upwork detail lookup failed.")
            detail_payload = decode_mcp_response(detail_result.text)
            # Upwork's detail response may omit the posting title even though
            # the search row contains the authoritative title. Preserve the
            # search identity in the nested posting before canonical validation.
            data = detail_payload.get("data") if isinstance(detail_payload, dict) else None
            data = data if isinstance(data, dict) else detail_payload
            posting = data.get("marketplaceJobPosting") if isinstance(data, dict) else None
            if not isinstance(posting, dict) and isinstance(detail_payload, dict):
                posting = detail_payload.get("marketplaceJobPosting")
            if isinstance(posting, dict):
                posting = dict(posting)
                if not posting.get("id"):
                    posting["id"] = str(job_id)
                if not isinstance(posting.get("title"), str) or not posting.get("title").strip():
                    posting["title"] = str(row.get("title") or "")
                detail_payload = dict(detail_payload)
                if isinstance(data, dict) and "marketplaceJobPosting" in data:
                    detail_data = dict(data)
                    detail_data["marketplaceJobPosting"] = posting
                    detail_payload["data"] = detail_data
                else:
                    detail_payload["marketplaceJobPosting"] = posting
            elif isinstance(detail_payload, dict):
                detail_payload = {**detail_payload, "id": str(job_id),
                                  "title": str(row.get("title") or "")}
            normalized = normalize_upwork_job(detail_payload)
            content = posting.get("content") if isinstance(posting, dict) else None
            original = content.get("description") if isinstance(content, dict) else None
            if normalized.get("description_status") != "full" or not isinstance(original, str) or not original.strip():
                raise JobReadError("Upwork did not return a complete original job description.")
            row.update({
                "description": original,
                "full_description": original,
                "description_clean": normalized["description_clean"],
                "description_status": "full",
            })
        except Exception as exc:
            reason = str(exc)[:700]
            row["description_fetch_error"] = reason
            errors.append({"job_id": str(job_id), "reason": reason})

    if errors and isinstance(parent, dict):
        parent["detail_fetch_errors"] = errors
    return rows if parent is None else parent
