# Web application

## Local development

1. Install Node.js 20 or newer.
2. From this directory run `npm install`.
3. The repository is preconfigured with the dedicated Upwork Supabase project using its public URL and publishable key. Optional: copy `.env.example` to `.env.local` to override these values for another deployment.
4. Never use a Supabase `service_role` key in browser environment variables.
5. Run `npm run dev` and open the Vite URL.
6. In another terminal, from the repository root install Python dependencies with `python -m pip install -r requirements.txt`.
7. Start the API with `uvicorn backend.app:app --reload`.

The Vite development server proxies `/api` to the local API on port 8000.

## Authentication and saved searches

When the app starts, it connects to the dedicated Upwork Supabase project by default. `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` may override the public project URL/key for a deployment. The UI supports the UI supports email/password registration, sign-in and sign-out through Supabase Auth. Saved searches are stored in the authenticated user's `saved_searches` table. Row Level Security must be enabled by applying the SQL migration in `../supabase/migrations/` to a dedicated Upwork project.

If the public Supabase configuration is deliberately removed, saved searches remain in the current browser's local storage. This is a clearly labelled local-only mode, not cloud sync. The repository contains only the publishable browser key; no service_role or secret key is embedded.

## Current implementation status

This is an early web foundation, not a production-ready integration. The API health endpoint works independently. The opportunities endpoint deliberately returns an explicit unavailable response until a permitted, authenticated source/provider is implemented. No demo, sample, mock, or seeded jobs are included.

Supabase project configuration is now wired to the dedicated live project and the database migration has been applied. The frontend build/CI does not perform live account registration or multi-user RLS acceptance tests; those still require a browser-level test. Email confirmation behavior depends on the Supabase project's Auth settings.
