# Web application

## Local development

1. Install Node.js 20 or newer.
2. From this directory run `npm install`.
3. Optional: copy `.env.example` to `.env.local` and fill in the public URL and publishable/anon key from a **dedicated Upwork AI Assistant Supabase project**.
4. Never use a Supabase `service_role` key in browser environment variables.
5. Run `npm run dev` and open the Vite URL.
6. In another terminal, from the repository root install Python dependencies with `python -m pip install -r requirements.txt`.
7. Start the API with `uvicorn backend.app:app --reload`.

The Vite development server proxies `/api` to the local API on port 8000.

## Authentication and saved searches

When both `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` are configured, the UI supports email/password registration, sign-in and sign-out through Supabase Auth. Saved searches are stored in the authenticated user's `saved_searches` table. Row Level Security must be enabled by applying the SQL migration in `../supabase/migrations/` to a dedicated Upwork project.

If Supabase is not configured, saved searches remain in the current browser's local storage. This is a clearly labelled local-only mode, not cloud sync. No secrets are embedded in the repository.

## Current implementation status

This is an early web foundation, not a production-ready integration. The API health endpoint works independently. The opportunities endpoint deliberately returns an explicit unavailable response until a permitted, authenticated source/provider is implemented. No demo, sample, mock, or seeded jobs are included.

Supabase authentication and cloud saved-search integration are implemented in the frontend but remain **unconfigured and unverified against a live Supabase project** until the project URL/key are supplied through local/deployment environment settings and the migration is applied. Email confirmation behavior depends on the Supabase project's Auth settings.
