# BriefReady

<img src="frontend/public/briefready-logo.png" alt="BriefReady logo" width="96">

**Turn a client request into an agreed brief and a plan you can deliver.**

BriefReady gives freelancers and small teams one place to clarify requirements, estimate work, manage scope, publish a brief, and track delivery with clients. Each accepted decision can update the estimate, working brief, and implementation plan, with a source trail for later review.

[Hosted application](https://briefready-workspace.vercel.app/) · [Source repository](https://github.com/karthik-kavuri/BriefReady) · [Final Round 3 submission](output/round3-final/BriefReady_Round3_Final_Submission.pdf) · [Original product walkthrough](output/round3-final/BriefReady_Round3_Final_Product.pdf) · [Testing report](TESTING_REPORT.md) · [Submission answers](SUBMISSION_ANSWERS.md)

Round 3 runs on Vercel and Railway. The public release check observed `f3b6fee` on both platforms and exercised demo login, project isolation, refresh and re-login. The [earlier live verification](output/round3-final/live-verification/REPORT.md) covers the independently hosted three-session walkthrough, including the saved-job retry. The application source is pinned to [f3b6fee](https://github.com/karthik-kavuri/BriefReady/tree/f3b6feee2c45cc6dfa5cae92eb7b00d67d302069). Later documentation changes do not alter the app.

## Start here for Round 3

Choose **Use demo account** on Freelancer Login. In Northstar Bookshop, compare the INR 10,000 cap with the INR 22,000 estimate. Sign out, choose the client demo in the same browser and edit a suggested answer. Selecting it does not submit it. The [submission report](output/round3-final/BriefReady_Round3_Final_Submission.pdf) includes a summary on page 2, a linked evidence map on page 3 and participant details on page 42.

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

Prerequisites are Git, Python 3.13, Node.js with npm, and two terminals. The verification environment used Node 26.0.0 and npm 11.12.1. Clone the public repository or extract the submission bundle, then work from the checkout root. Run the backend from `backend/` so its settings and local SQLite path resolve there.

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

Startup also runs Alembic migrations. The default local database is `backend/briefready.db`. The documented migration command was verified against a fresh SQLite file through `0022_brief_revision_controls`. Back up the database before applying migrations to an existing file. For local HTTP keep `COOKIE_SECURE=false`. Use secure cookies over HTTPS in deployment.

From the checkout root in terminal two:

```bash
cd frontend
npm ci
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). The same-origin health URL is [http://localhost:3000/api/health](http://localhost:3000/api/health) and FastAPI docs are at [http://127.0.0.1:8000/api/docs](http://127.0.0.1:8000/api/docs). To use another API origin, set `BACKEND_URL` when starting dev or when building the frontend. Use a hostname consistently to preserve cookies.

### AI configuration

Set the provider credential in the server-side `backend/.env`. Example placeholders for local setup follow.

```dotenv
DATABASE_URL=sqlite:///./briefready.db
COOKIE_SECURE=false
ALLOWED_ORIGINS=http://localhost:3000
COLLABORATION_KEY=<your-generated-fernet-key>
AI_ENABLED=true
AI_REQUIRED=false
AI_PROVIDER=adaption
ADAPTION_API_KEY=<your-server-side-key>
ADAPTION_MODEL=glm-5.3-flash
```

Adaption is the default; set `AI_PROVIDER=gemini`, `GEMINI_API_KEY` and `GEMINI_MODEL` to opt into Gemini. Optional review-model overrides and timeout settings are listed in [backend/.env.example](backend/.env.example). Restart the API after editing settings. With no key or `AI_ENABLED=false`, supported deterministic paths remain available. AI-backed suggestions need a provider. Set `AI_REQUIRED=true` for a real-provider acceptance run so unavailable AI cannot count as a pass. Keep project content and credentials off shared logs.

### Use demo account

On the [Freelancer Login](https://briefready-workspace.vercel.app/freelancer/login) or [Client Login](https://briefready-workspace.vercel.app/client/login) page, choose **Use demo account**. If you prefer the sign-in form, use the matching public demo credentials.

| Workspace | Email | Demo password |
| --- | --- | --- |
| Freelancer | `freelancer@demo.briefready.test` | `NorthstarDemo!` |
| Client | `client@demo.briefready.test` | `NorthstarDemo!` |

These credentials open a private, editable Northstar Bookshop copy in your browser for two hours. Sign out before choosing the other role **in the same browser** to revisit the same copy. A different browser profile starts a fresh copy. The client is already connected with project-lead permissions. The freelancer’s member list also shows the limited Catalogue Reviewer membership. Local demo access uses the same flow and requires the configured `COLLABORATION_KEY`.

To follow the [final submission walkthrough](output/round3-final/BriefReady_Round3_Final_Submission.pdf), open the Northstar demo and follow these steps.

1. In the freelancer workspace, open **Northstar Bookshop**. Review the original catalogue request and excluded online payments under **Client Request**.
2. In **Budget & Costs**, confirm the INR 10,000 client cap, INR 22,000 estimate and INR 12,000 gap. Open **Project Planner** for the recorded 15% progress and plan history.
3. Sign out and choose **Use demo account** on the client login page. The previously answered budget and Vercel hosting questions are visible. Try the open title-search question to see how suggestions and answers work. The sample brief includes its approval and revision history and can be downloaded as a PDF.
4. To practice undo, propose a new budget by editing the client’s answered budget question, then open **Project Group → My Activity**. Review and undo the pending amendment. Use group chat to leave a message, then return to the freelancer role to see the same project.

The demo uses the verified synthetic project snapshot. Opening it does not incur an AI generation call. New AI-assisted actions use the configured provider when available. For an empty-project exercise, create a normal account or follow the [replay instructions](TESTING_REPORT.md#replay).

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

The current checkout passed **385 backend tests** in 59.02 seconds against isolated SQLite, with two dependency deprecation warnings. The production build, standalone TypeScript check and lint passed. ESLint reported no warnings or errors. The Next.js lint command is deprecated. The [testing report](TESTING_REPORT.md) separates these checks from historical real-provider and hosted workflow evidence.

- **401 or no workspaces**. Sign in again through the correct role and hostname. A password change revokes other sessions.
- **403 or missing client features**. Verify the account’s role, the project membership, and the required section permissions.
- **429**. A per-process rate limit was reached. Wait for the limit window before trying repeatedly.
- **AI request pending**. Check the activity/status, provider configuration, and API health. Use the existing retry action for a failed job.
- **API proxy unavailable**. Confirm that the backend responds on 8000 or rebuild with the intended `BACKEND_URL`.

## Limits and next steps

External provider availability and ambiguous input affect AI performance. Suggestions can be withheld or retried. Estimates are editable planning figures. Long-lived live-stream reconnect, account recovery, email verification, distributed processing, production load, disaster recovery and formal accessibility or usability studies remain future work. The roadmap starts with retry guidance and recovery, then adds dependency visualization, acceptance-test traceability, and saved budget scenarios.

**Team Nexus · Kavuri Karthik · Solo participant · TryHackingMe Hackathon by We Code Coders.** **IIITDM Kancheepuram.** Karthik supplied product direction and requirements; Antigravity, Codex, and ChatGPT assisted development and documentation. [Attribution](docs/ATTRIBUTION.md) · [Historical Round 2 report](docs/ROUND2_REPORT.md)
