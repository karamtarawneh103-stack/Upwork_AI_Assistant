# Web application

## Local development

1. Install Node.js 20 or newer.
2. From this directory run `npm install`.
3. The repository is preconfigured with the dedicated Upwork Supabase project using its public URL and publishable key. Optional: copy `.env.example` to `.env.local` to override these values for another deployment.
4. Never use a Supabase `service_role` key in browser environment variables.
5. Run `npm run dev` and open the Vite URL.
6. In another terminal, from the repository root install Python dependencies with `python -m pip install -r requirements.txt`.
7. Start the API with `uvicorn backend.app:app --reload`.

The Vite development server proxies `/api` to the local API on port 8000. Set the server-side `SUPABASE_URL` environment variable to the dedicated Upwork Supabase project URL when running/deploying the API; never use a browser publishable key as a server secret.

## Authentication and saved searches

When the app starts, it connects to the dedicated Upwork Supabase project by default. `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` may override the public project URL/key for a deployment. The UI supports email/password registration, sign-in and sign-out through Supabase Auth. Saved searches are stored in the authenticated user's `saved_searches` table. Row Level Security must be enabled by applying the SQL migration in `../supabase/migrations/` to a dedicated Upwork project.

If the public Supabase configuration is deliberately removed, saved searches remain in the current browser's local storage. This is a clearly labelled local-only mode, not cloud sync. The repository contains only the publishable browser key; no service_role or secret key is embedded.

## Current implementation status

This is an early web foundation, not a production-ready integration. The API health endpoint works independently. The opportunities endpoint deliberately returns an explicit unavailable response until a permitted, authenticated source/provider is implemented. No demo, sample, mock, or seeded jobs are included.

The dedicated Upwork Supabase project is provisioned and the initial schema is applied. The API exposes protected `/api/v1/me`, saved-search endpoints, user-owned local opportunity import/listing (`POST /api/v1/my-opportunities/import`, `GET /api/v1/my-opportunities`), proposal draft endpoints, project/task endpoints with explicit human approval for task completion, and user-scoped Windows Agent lifecycle endpoints: `GET/POST /api/v1/agent-devices`, `POST /api/v1/agent-devices/{device_id}/heartbeat`, `DELETE /api/v1/agent-devices/{device_id}`, `POST /api/v1/agent-sync-runs`, and `PATCH /api/v1/agent-sync-runs/{run_id}`. Access tokens are verified against the project's JWKS, issuer, audience, and expiry; the user's JWT and the publishable key are forwarded to PostgREST so RLS remains authoritative. Configure `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` server-side using `backend/.env.example`. Device registration stores no Chrome cookies or Upwork session secrets. These API endpoints record device/sync lifecycle metadata only: they do not yet transfer opportunity payloads. Automated tests mock the database boundary; live JWT verification and multi-user RLS acceptance still require real authenticated browser/device tests. Email confirmation behavior depends on the Supabase project's Auth settings.


## Proposals and project workspace

The signed-in web workspace can create projects and tasks and save proposal drafts with English and Arabic text. Data is stored in the dedicated Supabase project with RLS. Completing a task requires an explicit human approval action. Proposal records remain drafts/review/approved/withdrawn; the API does not submit proposals to Upwork.

The local opportunity import API accepts only user-provided records and forcibly labels them `user_local`. It does not claim these are live Upwork listings. A permitted, verified Upwork source and Windows data-transfer implementation are still outstanding.


## AI assistance

The Backend includes authenticated Gemini-powered opportunity analysis and proposal drafting routes. Configure `GEMINI_API_KEY` server-side and explicitly set `GEMINI_MODEL` to the model you have checked for availability and free-tier quota using `backend/.env.example`. The key must never be placed in browser code or committed to GitHub. If the key is absent, the API returns an explicit 503. Quota/rate-limit failures are surfaced; there is no provider fallback, automatic retry, or paid-plan upgrade. AI-generated text is returned for human review and is not submitted to Upwork.


## Client and message workspace

The signed-in workspace supports user-entered client records and copied message history. Gemini can analyze a pasted message and suggest a response in English and Arabic. The suggestion is review-only: no message is sent, and no automated Upwork interaction is performed.
