# Architecture Decision: Remove the Windows Agent and migrate to an authorized cloud provider

**Status:** Accepted direction; implementation gated on written Upwork authorization  
**Date:** 2026-12-15  
**Repository:** tarawneh123/Upwork_AI_Assistant  
**Base commit:** ba9b6a8a46647a6f4909b1f9ab11030a0f974694

## Decision

The product must not require users to install, run, or maintain a Windows Agent. Live Upwork data access should move behind a server-side provider interface and be implemented only through an integration that Upwork has explicitly authorized for this SaaS use case.

This decision does **not** authorize scraping Upwork pages, replaying browser cookies, sharing one user's OAuth credentials across tenants, or bypassing OAuth callback restrictions.

## Verified constraints (2026-12-15)

1. Upwork's official MCP endpoint is hosted at https://mcp.upwork.com/mcp and uses per-user OAuth 2.1.
2. Upwork's current MCP guidance says custom hosted agents/websites need an Upwork-approved OAuth callback URL. It states that custom callback URLs are not currently being allowlisted. A local agent can avoid that callback restriction, but this product explicitly rejects local agents.
3. Upwork's commercial API guidance says commercial API access is available only to selected commercial partners with prior written permission. The published API-key request path is described as personal/internal use, not commercial SaaS distribution.
4. Upwork MCP/API terms and retention rules must be reviewed before deciding what job content, identifiers, or derived data may be persisted. Existing database rows must not be bulk-deleted or silently reclassified during this migration.

Official references:
- https://www.upwork.com/ai/mcp
- https://support.upwork.com/hc/en-us/articles/17995890765459--Commercial-API-use
- https://support.upwork.com/hc/en-us/articles/115015857647--How-to-request-an-API-key-from-Upwork
- https://www.upwork.com/legal

## Target architecture

    Web application
        |
        | authenticated user request / saved search criteria
        v
    Backend provider interface
        |
        +--> Authorized Upwork cloud provider (only after written approval)
        |
        +--> User-controlled import provider (explicitly labeled user_local)
        |
        +--> Unavailable provider state (honest, actionable status)
        |
        v
    Existing normalization, authorization, AI analysis, and workspace services

The provider interface must keep source acquisition independent from job normalization, scoring, analysis, proposal drafting, saved searches, user decisions, projects, clients, and notifications.

## Required invariants

- No Windows Agent, desktop companion, local CLI, local browser, browser extension, or device heartbeat is required by the product.
- No website scraping, browser-cookie extraction, password collection, or unofficial web endpoints.
- Each tenant authorizes its own Upwork account through an approved OAuth flow. No shared account credentials or cross-tenant token reuse.
- Never expose Upwork access/refresh tokens to the browser. If authorized, encrypt tokens at rest, scope them to the owning tenant, support revocation, and redact them from logs.
- Keep search user-initiated by default. Respect Upwork rate limits; do not implement frequent polling or broad crawling.
- Preserve the existing human-in-control rule: AI may analyze and draft; users approve any consequential action.
- Clearly distinguish upwork_live from user_local. Never label imported data as live Upwork data.
- Do not invent, seed, or fabricate job records when a provider is unavailable.
- Preserve all existing user data, profiles, decisions, proposals, projects, tasks, and workspace settings. No destructive schema changes as part of the first migration step.
- Before persisting Upwork MCP results, obtain written clarity on retention, caching, derived scores, and multi-tenant SaaS display rights.

## Migration plan

### Phase 0 — Safe transition (current)
- Record this decision and freeze new Windows-Agent dependencies in new development.
- Keep the existing database tables and historical rows intact.
- Do not remove the current queue or agent code until the web application no longer references it and a rollback path is verified.
- Keep manual import clearly labeled as user-provided/local data.
- Display a truthful unavailable/authorization-pending state for live Upwork search; do not pretend a cloud provider exists.

### Phase 1 — Provider-neutral application contract
- Introduce a backend provider contract for search, job detail retrieval, health/status, and source metadata.
- Separate provider-specific response parsing from normalize_upwork_jobs.
- Keep current normalization and database safety protections as downstream components.
- Add tests for provider unavailable, provider authorization missing, rate-limit responses, revoked authorization, malformed provider responses, and tenant isolation.
- Change the UI so no Windows device registration or heartbeat is needed. Keep existing saved job records and user workflows available.
- Retain legacy endpoints/tables temporarily for rollback only; mark them deprecated after frontend removal.

### Phase 2 — Obtain Upwork authorization
Contact partnerships@upwork.com to request:
- commercial SaaS/API partnership review for Upwork AI Assistant;
- approved server-side OAuth callback registration for the production domain, if MCP is the supported route;
- confirmation that per-user OAuth authorization is permitted for a multi-tenant SaaS;
- written rules for storing/displaying job content, full descriptions, job IDs/links, derived AI scores, notes, and user decisions;
- allowed caching/retention periods, deletion obligations, rate limits, and any certification requirements.

Do not implement production credentials or token storage until the authorization path and terms are confirmed.

### Phase 3 — Authorized cloud provider
Only after written approval:
- implement the approved OAuth callback and tenant-bound token vault;
- add token refresh, revocation, encryption, audit logging, and rate-limit handling;
- implement user-triggered search and detail retrieval through approved MCP/API tools;
- verify that full descriptions are genuinely complete before saving;
- preserve the existing upsert and ownership/RLS boundaries;
- run end-to-end tests with an explicitly authorized account.

### Phase 4 — Retire legacy Windows Agent
Only after Phase 3 passes end-to-end:
- remove Windows Agent setup prompts, device selection, heartbeat polling, and queue-based search UI;
- deprecate/remove agent routes and queue tables in a separate reviewed migration;
- retain historical user data and audit information according to applicable retention requirements;
- remove Windows executable packaging from CI;
- update documentation and release notes.

## Release gate

The app must not claim that live cloud search is available until Upwork authorization, OAuth, a real search response, complete job-detail retrieval, tenant isolation, data-retention compliance, and production deployment have all been verified. If authorization is denied or unavailable, live Upwork search remains explicitly unavailable; local user imports and all unrelated workspace features continue to work.
