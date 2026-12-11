# Deployment notes

The application is two services: a Next.js frontend and a FastAPI backend with a
SQLite database. The frontend proxies `/api/*` to the backend server-side, so the
browser only needs to reach the frontend origin.

**Status:** live at https://briefready-workspace.vercel.app with a Vercel frontend, Railway API, persistent database volume, and server-side Adaption GLM 5.2 configuration. The previous frontend URL remains available. Project brief PDFs download in the browser with lazy-loaded PDF tools.
The container path below is ready but was not built here (Docker is not installed on
this machine).

---

## Option A — Docker Compose (single host with a volume)

```bash
docker compose up --build -d
# http://localhost:3000
```

- `briefready-data` volume holds `/data/briefready.db`; it survives container restarts.
- The backend runs Alembic migrations at startup.
- Set `GEMINI_API_KEY` in the environment or a `.env` file next to `docker-compose.yml`.
- For a public HTTPS deployment, put Caddy/nginx in front of the `web` service, set
  `COOKIE_SECURE=true`, and set `ALLOWED_ORIGINS` to the public origin.

This option works on any Docker host with a persistent volume (Fly.io, Railway,
Render with a disk, a VPS).

## Option B — Vercel frontend + persistent backend

1. Deploy the backend to a host that offers a persistent disk or a managed Postgres
   URL. Example: Render Web Service with a disk mounted at `/data`:
   - Build: `pip install -r backend/requirements.txt`
   - Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Env: `DATABASE_URL=sqlite:////data/briefready.db`, `COOKIE_SECURE=true`,
     `ALLOWED_ORIGINS=https://your-app.vercel.app`, `GEMINI_API_KEY=…` (optional).
2. Deploy the frontend to Vercel:
   - Root directory: `frontend`
   - Env: `BACKEND_URL=https://your-backend.example.com`
3. Verify `https://your-app.vercel.app/api/health` returns `200` through the rewrite.

**SQLite caveat:** Vercel functions and Render free instances without a disk use an
ephemeral filesystem. A SQLite file there loses projects on restart or redeploy.
Use a disk/volume or point `DATABASE_URL` at a managed Postgres instance. The models
are portable SQLAlchemy; no SQLite-specific column types are used.

## Option C — Local demo

FastAPI on `127.0.0.1:8000`, Next.js on `localhost:3000`, as documented in the README.
The session cookie is first-party because of the Next rewrite; no CORS is needed.

## Environment variables

| Variable | Default | Notes |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./briefready.db` | Use an absolute path on a mounted disk in production. |
| `SESSION_COOKIE` | `br_session` | HttpOnly anonymous session. |
| `COOKIE_SECURE` | `false` | Set `true` behind HTTPS. |
| `ALLOWED_ORIGINS` | `http://localhost:3000` | Only needed for direct cross-origin API calls. |
| `GEMINI_API_KEY` | empty | Server-side only. Empty → rules-only mode. |
| `GEMINI_MODEL` | `gemini-3.6-flash` | Recorded as `analysis_model` on each project. |
| `AI_ENABLED` | `true` | Set `false` to force deterministic mode even with a key. |
| `GEMINI_TIMEOUT_SECONDS` | `6` | Per provider attempt. Failed attempts fall back to rules and disclose the failure. |
| `NEXT_DIST_DIR` | `.next` | Optional frontend output directory for isolated local review. |
| `MAX_REQUEST_CHARS` | `8000` | Request body cap. |
| `RATE_LIMIT_PER_MINUTE` | `40` | In-process limiter; per worker. |
| `BACKEND_URL` | `http://127.0.0.1:8000` | Frontend-only setting for the `/api` rewrite. |

## Pre-flight checklist

```bash
cd backend && pytest -q
cd ../frontend && npx tsc --noEmit && npm run build
curl -s https://YOUR_HOST/api/health
# expect: {"status":"ok","environment":"production","ai_configured":true|false,...}
```

Confirm:

- [ ] Health endpoint returns `200` through the frontend origin.
- [ ] Create a project, refresh the page, project still exists.
- [ ] Second browser profile cannot see the first project (`404` on direct URL).
- [ ] `COOKIE_SECURE=true` with HTTPS.
- [ ] Database file is on a persistent volume.
- [ ] No `.env`, key or database file is committed.


## Railway project prepared during deployment

- Project `BriefReady`, ID `b005222c-c8a7-4e11-9c00-81b5423c9c4a`.
- Production environment `8b0369bf-60d8-4295-b664-def817d0df86`.
- API service `briefready-api`, ID `c7292f6d-70b0-4f4c-a3ae-10406be1432b`.
- Persistent 500 MB volume mounted at `/data`.
- Repository backend root `/backend`, Dockerfile `Dockerfile`, health check `/api/health`.
- The cloud API starts without a Gemini key until server-side provider configuration is supplied. Its deterministic mode remains available.
