# Production deployment

Live: https://briefready-workspace.vercel.app/
Repository: https://github.com/karthik-kavuri/BriefReady
API: https://briefready-api-production.up.railway.app/api/health

Frontend: Next.js 15.5.29 on Vercel, project ID
`prj_9V0ookTx62IPE0sAR9mBrXfBXNXQ`. Backend: FastAPI on Railway, service
`c7292f6d-70b0-4f4c-a3ae-10406be1432b` in project
`b005222c-c8a7-4e11-9c00-81b5423c9c4a`, environment
`8b0369bf-60d8-4295-b664-def817d0df86`.

SQLite file `/data/briefready.db` lives on the existing 500 MB volume
`66d38aea-6d28-4738-8311-8a674fc240e0`. Do not reset, replace or delete it.
A fixture created before deployment remained accessible afterwards in its owning
session and returned 404 to another session. This verifies observed redeploy
persistence; backup/restore disaster recovery has not been exercised.

## Source deployment workflow

The Railway GitHub integration was unavailable in the existing account. The retained
service starts from official `python:3.13-slim`, fetches a pinned public GitHub ZIP,
verifies SHA-256, installs pinned backend requirements, applies additive migrations
and starts one uvicorn worker. This is reproducible but depends on GitHub/PyPI at
startup. A direct container build is a future operational improvement; the included
Docker Compose configuration was not executed because Docker is unavailable locally.

1. Run backend tests and frontend typecheck/lint/build; push the verified source.
2. Download the pinned commit archive and calculate SHA-256.
3. Update only Railway's source bootstrap commit/checksum; retain volume and variables.
4. Set `APP_REVISION` to that release and redeploy.
5. Deploy `frontend` with Vercel CLI and `--build-env BRIEFREADY_REVISION=<release>`.
6. Set the existing `briefready-workspace.vercel.app` alias to the READY deployment.
   The older `frontend-self-theta-85.vercel.app` remains available.
7. Check health, frontend metadata revision, real inference, cookie isolation and a
   retained pre-deploy fixture. Health configuration alone does not prove inference.

## Runtime configuration

| Setting | Production value/purpose |
| --- | --- |
| AI_PROVIDER | adaption |
| ADAPTION_MODEL | gemma-4-26b-a4b-it |
| ADAPTION_API_KEY | Server-only secret; never shown or committed |
| ADAPTION_TIMEOUT_SECONDS | 25 |
| ADAPTION_MAX_OUTPUT_TOKENS | 8192 |
| DATABASE_URL | sqlite:////data/briefready.db |
| ENVIRONMENT | production |
| COOKIE_SECURE | true |
| ALLOWED_ORIGINS | Existing public frontend origins |
| BACKEND_URL | Railway origin, server-side Next.js proxy |
| APP_REVISION | Backend release marker |
| BRIEFREADY_REVISION | Frontend build marker |

The default provider is Adaption. Missing selected-provider credentials produce
rules mode; the app never asks judges for a key. Legacy Gemini code remains optional
but is not the production provider. No automatic retry follows a billable timeout.

Local setup uses backend/.env (ignored), backend/.venv and frontend npm ci/build/start.
The final browser audit used isolated `/tmp/briefready-final-audit.db` on port 8001
and frontend port 3001. User development records were preserved.

## Operational limits

Single-worker in-process rate limits; anonymous cookie recovery unavailable; SQLite
serializes writers; no shared worker queue or monitoring SLA. Dependency scans and
log review are snapshots. No API credit balance or sustained-load result is claimed.
