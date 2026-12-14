# Web application

## Local development

1. Install Node.js 20 or newer.
2. From this directory run `npm install`.
3. Run `npm run dev` and open the Vite URL.
4. In another terminal, from the repository root install Python dependencies with `python -m pip install -r requirements.txt`.
5. Start the API with `uvicorn backend.app:app --reload`.

The Vite development server proxies `/api` to the local API on port 8000.

## Current implementation status

This is the first web foundation, not a production-ready integration. The API health endpoint works independently. The opportunities endpoint deliberately returns an explicit unavailable response until a permitted, authenticated source/provider is implemented. No demo, sample, mock, or seeded jobs are included.
