# Real Estate RAG

The complete-stack setup and integration reference is in [backend/README.md](backend/README.md).

## Run locally

1. In `backend/`, create and activate `.venv`, install `requirements.txt`, copy `.env.example` to `.env`, then start:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   uvicorn app.main:app --reload
   ```

2. In `frontend/`, copy `.env.example` to `.env.local` and run:

   ```powershell
   npm run dev
   ```

3. Open `http://localhost:3000`. The frontend API URL defaults in `.env.example` to `http://localhost:8000/api/v1`; backend CORS defaults to the matching `http://localhost:3000` origin. Keep `GROQ_API_KEY` only in the backend environment. Set the backend `FRONTEND_URL` and frontend `NEXT_PUBLIC_API_BASE_URL` to the deployed origins when running outside local development.

The backend API documentation is at `http://localhost:8000/docs`. Chat history is stored in this browser only; the backend has no conversation-history API.