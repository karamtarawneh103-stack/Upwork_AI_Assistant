"""Parsing and page-state helpers for read-only Upwork MCP job search."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any


class JobReadError(RuntimeError):
    pass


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
        value = json.loads(candidate)
    except json.JSONDecodeError:
        # Some Codex versions include a short preface. Find one complete JSON value,
        # respecting strings and escapes instead of truncating at the first brace.
        start = next((i for i, char in enumerate(candidate) if char in "[{"), None)
        value = None
        if start is not None:
            opening = candidate[start]
            closing = "]" if opening == "[" else "}"
            depth, quoted, escaped, end = 0, False, False, None
            for i in range(start, len(candidate)):
                char = candidate[i]
                if quoted:
                    if escaped: escaped = False
                    elif char == "\\": escaped = True
                    elif char == '"': quoted = False
                    continue
                if char == '"': quoted = True
                elif char in "[{": depth += 1
                elif char in "]}":
                    depth -= 1
                    if depth == 0:
                        end = i + 1
                        break
            if end is not None:
                try: value = json.loads(candidate[start:end])
                except json.JSONDecodeError: value = None
        if value is None:
            raise JobReadError(f"Unexpected non-JSON response: {raw[:1200]}")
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
            for key in ("structuredContent", "result", "data"):
                nested = value.get(key)
                if isinstance(nested, (dict, list)):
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
