"""Server-side Gemini Interactions API adapter.

No prompts or provider credentials are persisted. Calls are made only after an
authenticated user explicitly requests an AI operation.
"""
from __future__ import annotations

import os
from typing import Any

import httpx
from fastapi import HTTPException

GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"


def generate_text(*, system_instruction: str, user_input: str, max_output_tokens: int = 1800) -> str:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail={"code": "ai_provider_not_configured", "message": "Gemini API is not configured on the server. No paid provider fallback is used."},
        )
    model = os.getenv("GEMINI_MODEL", "").strip()
    if not model:
        raise HTTPException(
            status_code=503,
            detail={"code": "ai_model_not_configured", "message": "Set an explicitly approved Gemini model in GEMINI_MODEL before enabling AI calls."},
        )
    try:
        response = httpx.post(
            GEMINI_ENDPOINT,
            headers={
                "x-goog-api-key": api_key,
                "Content-Type": "application/json",
                "Api-Revision": "2026-05-20",
            },
            json={
                "model": model,
                "system_instruction": system_instruction,
                "input": user_input,
                "generation_config": {"max_output_tokens": max_output_tokens},
            },
            timeout=90.0,
        )
    except httpx.TimeoutException as exc:
        raise HTTPException(
            status_code=504,
            detail={"code": "ai_provider_timeout", "message": "Gemini did not respond before the request deadline."},
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail={"code": "ai_provider_unavailable", "message": "Could not reach the configured AI provider."},
        ) from exc
    if response.status_code == 429:
        raise HTTPException(
            status_code=429,
            detail={"code": "ai_quota_exhausted_or_limited", "message": "Gemini rejected the request due to quota or rate limits. No alternate paid provider was called."},
        )
    if response.status_code in (401, 403):
        raise HTTPException(
            status_code=503,
            detail={"code": "ai_provider_credentials_rejected", "message": "Gemini rejected the configured credentials or project access."},
        )
    if response.status_code >= 500:
        raise HTTPException(
            status_code=503,
            detail={"code": "ai_provider_temporarily_unavailable", "message": "Gemini is temporarily unavailable. No automatic retry or provider fallback was attempted."},
        )
    if response.status_code >= 400:
        raise HTTPException(
            status_code=502,
            detail={"code": "ai_provider_request_failed", "message": "Gemini rejected the request. Check the configured model and request settings."},
        )
    data: dict[str, Any] = response.json()
    output_text = data.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text.strip()
    # Interactions API responses expose model output in "steps" (type
    # "model_output"); retain "output" parsing for compatible response variants.
    response_items = data.get("steps")
    if not isinstance(response_items, list):
        response_items = data.get("output", [])
    fragments: list[str] = []
    for item in response_items:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "text" and isinstance(item.get("text"), str):
            fragments.append(item["text"])
        content_items = item.get("content", [])
        if isinstance(content_items, list):
            for content in content_items:
                if isinstance(content, dict) and content.get("type") == "text" and isinstance(content.get("text"), str):
                    fragments.append(content["text"])
    result = "\n".join(fragment for fragment in fragments if fragment.strip()).strip()
    if not result:
        raise HTTPException(
            status_code=502,
            detail={"code": "ai_provider_empty_response", "message": "Gemini returned no usable text output."},
        )
    return result
