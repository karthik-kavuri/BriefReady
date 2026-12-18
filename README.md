# BriefReady

<img src="frontend/public/briefready-logo.png" alt="BriefReady logo" width="96">

**Turn a client request into an agreed brief and a plan you can deliver.**

BriefReady gives freelancers and small teams one place to clarify requirements, estimate work, manage scope, publish a brief, and track delivery with clients. Each accepted decision can update the estimate, working brief, and implementation plan, with a source trail for later review.

[Hosted application](https://briefready-workspace.vercel.app/) · [Source repository](https://github.com/karthik-kavuri/BriefReady) · [Round 3 product PDF](output/round3-final/BriefReady_Round3_Final_Product.pdf) · [Submission bundle](output/round3-final/BriefReady_Round3_Submission_Pack.zip) · [Testing report](TESTING_REPORT.md) · [Submission answers](SUBMISSION_ANSWERS.md)

The public service and GitHub main were reachable on 18 December 2026 and pointed to release `4af0148`. The Round 3 workflow and screenshots describe the newer local checkout. Use the local walkthrough below to try that build.

## Workspaces

| Freelancer | Client |
| --- | --- |
| Sign up and return to a private project dashboard. | Make a client account and connect each project with its issued token and password. |
| Submit a client request, review confirmed or excluded scope and source quotes, then resolve prioritized clarification questions. | See questions and progress when permitted. Choose an AI answer draft, edit it, and submit it explicitly. |
| Review conflicts and pending scope changes; adjust estimates and apply a budget recommendation if appropriate. | A submitted answer is attributed to its author. Compatible answers update project facts; conflicting changes remain in review. |
| Edit the working brief, track deliverables, download a PDF, and see shared brief revisions and approvals. | Read or download the shared brief, approve its exact revision, or request changes when permitted. |
| Generate and edit phases, tasks, subtasks, dependencies and acceptance criteria. Track completion and review planner revisions. | Follow permitted phases or tasks and use the project chat, activity, and personal change history when enabled. |
| Create a group and issue memberships with individual permissions; suspend or rotate access. | Preview and reverse eligible changes you authored. Later accepted decisions or approvals can block reversal. |

### How the pieces fit

```mermaid
flowchart LR
  F[Freelancer browser] --> N[Next.js App Router]
  C[Client browser] --> N
  N -->|same-origin API proxy| B[FastAPI]
  B --> G[Account, project and permission checks]
  G --> D[(SQLite + Alembic)]
  G --> J[Background jobs and agent orchestrator]
  J --> A[Adaption or Gemini]
  A --> V[Structured output and evidence checks]
  V --> D
  B -->|permission-filtered snapshots and live events| N
```

The frontend uses Next.js 15.5.29, React 19, TypeScript, Tailwind CSS, Radix UI, Tiptap, Recharts, and pdfmake. The backend uses Python, FastAPI, Pydantic, SQLAlchemy, Alembic, and HTTPX. SQLite stores account and session records, projects and evidence, budgets, brief and plan revisions, collaboration, suggestions, and agent/job state. It uses WAL and foreign keys. The documented hosted stack is Vercel and Railway with persistent SQLite storage.

The orchestrator routes intake, extraction, question generation and replies, planning, document synthesis, and stakeholder suggestions to specialized stages. Pydantic validates the response shape. The backend checks exact evidence, supported meaning, operation IDs, current revisions, and the requester’s access before persistence. Costs use integer minor units, and optional-feature selection uses a deterministic knapsack calculation. Human actions authorize paid scope and immutable approvals. Live events prompt each workspace to fetch its own permission-filtered view.

| Path | Contents |
| --- | --- |
| `frontend/app`, `frontend/components`, `frontend/lib` | Routes, project and client UI, data contracts and API wiring |
| `backend/app/routers`, `backend/app/services` | Account and project APIs, collaboration, evidence, plans, pricing and revisions |
| `backend/app/agents` | Shared orchestration, stage prompts, schemas and specialist logic |
| `backend/alembic`, `backend/tests` | Schema migrations and regression suite |
| `backend/scripts/auth`, `scripts` | Isolated local demo seed, verification and document generation |
| `docs`, `output/round3-final` | Historical project documentation and Round 3 evidence |

## Run the local build

Prerequisites are Git, Python 3.13, Node.js with npm, and two terminals. The verification environment used Node 26.0.0 and npm 11.12.1. For the exact Round 3 build, extract the submission bundle and work from its root. The public repository link is the hosted baseline until Round 3 is published. Run the backend from `backend/` so its settings and local SQLite path resolve there.

```bash
cd backend
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
```

For a first-time environment, generate a Fernet key and place it at `COLLABORATION_KEY` in `backend/.env`. Keep that value private and stable. It protects retrievable membership credentials.

```bash
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
python -c 'from app.db import run_migrations; run_migrations()'
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Startup also runs Alembic migrations. The default local database is `backend/briefready.db`. Keep a backup before applying migrations to an existing database. Leave `COOKIE_SECURE=false` for local HTTP and use secure cookies over HTTPS in deployment.

From the checkout root in terminal two:

```bash
cd frontend
npm ci
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). The same-origin health URL is [http://localhost:3000/api/health](http://localhost:3000/api/health) and FastAPI docs are at [http://127.0.0.1:8000/api/docs](http://127.0.0.1:8000/api/docs). To use another API origin, set `BACKEND_URL` when starting dev or when building the frontend. Use a hostname consistently to preserve cookies.

### AI configuration

Set the desired credential in the server-side `backend/.env`; use placeholder text only in documentation.

```dotenv
AI_ENABLED=true
AI_REQUIRED=false
AI_PROVIDER=adaption
ADAPTION_API_KEY=<your-server-side-key>
ADAPTION_MODEL=glm-5.3-flash
```

Adaption is the default; set `AI_PROVIDER=gemini`, `GEMINI_API_KEY` and `GEMINI_MODEL` to opt into Gemini. Optional review-model overrides and timeout settings are listed in [backend/.env.example](backend/.env.example). Restart the API after editing settings. With no key or `AI_ENABLED=false`, supported deterministic paths remain available. AI-backed suggestions need a provider. Set `AI_REQUIRED=true` for a real-provider acceptance run so unavailable AI cannot count as a pass. Keep project content and credentials off shared logs.

### Isolated local judge accounts

Stop your local backend, then run these commands from `backend/` in the active virtual environment. They target a disposable local database. Reuse the same Fernet key in `.env` on subsequent runs.

```bash
export ENVIRONMENT=development DATABASE_URL=sqlite:////tmp/briefready-auth-test.db
export AI_ENABLED=false AI_REQUIRED=false COOKIE_SECURE=false
python scripts/auth/seed_test_accounts.py
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

| Entry | Email | Password |
| --- | --- | --- |
| Freelancer Login | `freelancer.test@briefready.local` | `BriefReady-Freelancer-2026!` |
| Client Login | `client.test@briefready.local` | `BriefReady-Client-2026!` |
| Add Project | Token `briefready-local-test-token-2026` | `BriefReady-Project-2026!` |

The accounts use normal login and the seeded client already has one connection. To practice connecting, remove it from client settings, then select **Add Project** and enter the sample credentials. The isolated fixture tests account login and project access. For the full AI demonstration, enable your provider, start another project, and paste the bookshop request in [the testing report](TESTING_REPORT.md#replay). Use separate browser profiles for freelancer and client.

### Checks and troubleshooting

```bash
# backend/
python -m pytest -q

# frontend/
npm run build
npm run typecheck
npm run lint
npm run start
```

The production build, standalone types, and lint passed. The backend run had **377 passing tests**. See [the testing report](TESTING_REPORT.md) for real-provider, browser, and hosted evidence.

- **401 or no workspaces**. Sign in again through the correct role and hostname. A password change revokes other sessions.
- **403 or missing client features**. Verify the account’s role, the project membership, and the required section permissions.
- **429**. A per-process rate limit was reached. Wait for the limit window before trying repeatedly.
- **AI request pending**. Check the activity/status, provider configuration, and API health. Use the existing retry action for a failed job.
- **API proxy unavailable**. Confirm that the backend responds on 8000 or rebuild with the intended `BACKEND_URL`.

## Limits and next steps

External provider availability and ambiguous input affect AI performance. Suggestions can be withheld or retried. Estimates are editable planning figures. Account recovery and email verification, distributed processing and load testing, disaster recovery drills, and formal accessibility or usability studies remain future work. The roadmap starts with release parity and recovery, then adds dependency visualization, acceptance-test traceability, and saved budget scenarios.

**Team Nexus · Kavuri Karthik · Solo participant · TryHackingMe Hackathon by We Code Coders.** The intake document identifies IIITDM Kancheepuram and labels the affiliation unverified. Karthik supplied product direction and requirements; Antigravity, Codex, and ChatGPT assisted development and documentation. [Attribution](docs/ATTRIBUTION.md) · [Historical Round 2 report](docs/ROUND2_REPORT.md)
