# Kiran Portfolio + Project CMS

A vertical-scrolling portfolio with a FastAPI backend and admin dashboard. Project 01 is the uploaded Internal Knowledge Assistant frontend, rebuilt as a browser-based interactive demo shell.

## Run locally (Windows PowerShell)

```powershell
cd kiran-portfolio
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
# Edit .env and set a long ADMIN_TOKEN
uvicorn app.main:app --reload
```

Open the portfolio at `http://127.0.0.1:8000` and admin at `http://127.0.0.1:8000/admin`.

## Deploy on Railway

1. Push this project folder to a GitHub repository.
2. In Railway, create a new project and deploy that GitHub repository.
3. Set the service **Start Command** to:
   `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. Add a Railway **Volume** and mount it at `/app/storage`.
5. Add these service variables:
   - `ADMIN_TOKEN` = a long, unique random secret
   - `PORTFOLIO_STORAGE_DIR` = `/app/storage`
6. Deploy, then open **Settings → Networking → Generate Domain**.
7. Check `https://YOUR-DOMAIN/health` returns `{"status":"ok"}`.

The volume is required: Railway's ordinary deployment filesystem is ephemeral. The app stores its SQLite database and uploaded images under `PORTFOLIO_STORAGE_DIR`, so mounting `/app/storage` preserves both across deployments.

## Admin dashboard

Open `/admin`, enter the `ADMIN_TOKEN`, and add/edit/delete projects. Use `display_order` to control the scroll sequence, and choose Published or Draft. Draft projects are not shown publicly.

## Project 01: interactive RAG demo

The uploaded ZIP contained a Streamlit client that called `POST /chat` with `{ "question": "...", "top_k": 5 }` and expected `{ "answer": "...", "citations": [...] }`. The actual RAG FastAPI backend was not included.

To connect it:
1. Deploy your RAG backend separately (or make its API publicly reachable over HTTPS).
2. In Admin, edit **Internal Knowledge Assistant**.
3. Set **FastAPI demo URL** to the backend endpoint, e.g. `https://your-rag-api.example.com/chat`.
4. Save. The public project page will show an interactive chat modal and citations.

The portfolio server proxies requests to the RAG API, so the browser does not need the backend's private credentials. Ensure the RAG API has appropriate authentication/rate limits if the demo is public.

## Production notes

- Never commit `.env`, secrets, database files, or uploaded user data.
- Use HTTPS and a strong `ADMIN_TOKEN`.
- The built-in admin uses one shared token, not a full user-account system. For a larger public CMS, implement proper sessions, CSRF protection, rate limiting and audit logging.
- The RAG backend must permit requests from the portfolio server if it uses network allowlists.
