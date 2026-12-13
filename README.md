# BriefReady

**Turn a vague client request into an evidence-backed, editable project brief.**

BriefReady keeps the original message, separates what the client actually said from
what is vague or missing, asks prioritised questions, tracks the reply, and turns the
agreed facts into a brief, a deliverables checklist and a cost model. No login, no
client portal. Paste the text as it arrived.

> Round 2 (The Build) submission — We Code Coders / TryHackingMe.
> Solo project by Kavuri Karthik (Team Nexus).

![BriefReady redesigned workspace](docs/screenshots/dashboard-desktop.jpg)

---

## What works today

### Mandatory workflow (implemented end to end)

| Step | Behaviour |
| --- | --- |
| Paste request | The verbatim text is stored as an immutable request snapshot. Max 8,000 characters. |
| Analyse | Each item is **Confirmed**, **Unclear** or **Missing**. Confirmed/unclear/excluded items keep an exact character-for-character quotation and source offsets. Missing decisions never carry a quote because nothing was said. |
| Review evidence | Every quote is rendered next to the finding. Vague wording ("modern", "quickly"), conditionals ("might add") and negations ("do not need login") are classified, not guessed. |
| Clarify | Prioritised questions (1–5) are generated from the actual findings, not a fixed script. Questions can be edited, reprioritised, hidden, deleted or copied. Copy all unanswered questions in one click. |
| Paste reply | The full reply is stored in Response History. Answers are matched to open questions, and the matched quote is kept as evidence. |
| Working brief | Budget, deadline, hosting, content ownership, payment provider and other answers become confirmed requirements. Unanswered decisions stay **To be confirmed**. |
| Deliverables | A checklist with client-confirmed and proposed items. Ticking an item records delivery only; it never changes scope. |
| Agree | The brief can be edited by hand, copied, approved and versioned. Approved versions are immutable snapshots with a note. |
| Costs | Feature-level estimates in integer paise, essential/optional flags, editable prices, and a 0/1-knapsack recommendation under the client budget. Nothing is applied without approval. |

### Three genuine innovations

1. **Evidence-Locked Adaptive Clarification** — every confirmed or unclear claim is
   bound to a verified substring of the source. The AI cannot introduce a finding
   whose quote is not in the text. Negation/conditional/uncertain wording can only
   downgrade a claim, never upgrade it. Missing decisions are feature-gated: a
   payment-gateway question is only asked when payments were requested.
2. **Version-Aware Scope Intelligence** — later messages are parsed into individual
   add/remove proposals. Each proposal needs its own **Yes / No / Review later**
   decision; nothing is auto-applied. Explicit deliverable lists ("deliverables should
   include…") are treated as clarification, while an instruction to "Add X" still
   requires a decision. Conflicting facts (e.g. budget ₹40,000 → ₹35,000) open a
   conflict that must be resolved; the stored value is never silently overwritten.
3. **0/1 Knapsack budget optimisation** — essential features are reserved first, then
   optional features are selected to maximise priority value under the remaining
   budget. The DP runs over the priority-value dimension with bitmask
   reconstruction, deterministic tie-breaking (max value → min cost → fewest
   features → alphabetical), and stable ordering. The result is a proposal with an
   Apply button.

---

## Architecture

```
Browser
  │  same-origin /api/*
  ▼
Next.js 15 (App Router, TypeScript, Tailwind)   :3000
  │  server-side rewrite (BACKEND_URL)
  ▼
FastAPI + Pydantic + SQLAlchemy                 :8000
  │
  ├── one agent orchestrator + versioned feature-prompt registry
  ├── deterministic tools: rules, evidence, pricing, knapsack, questions
  ├── Adaption AI structured output (GLM 5.3 Flash; optional Gemini support)
  ├── evidence gate + semantic support gate
  └── SQLite (WAL, foreign keys ON, Alembic migrations)
```

The orchestrator runs feature-specific agents for extraction, evidence
verification, clarification, conflicts, scope, deliverables, pricing, the brief
and final review. Validated plans are applied by `workspace.py`, the single state
writer; AI never writes project rows directly. A model failure falls back to the
deterministic rules and reports `ai_status` honestly. The product remains the
Round 2 tabbed workspace: there is no separate agent dashboard or chatbot. See
[agentic verification](docs/AGENTIC_ENGINE.md).

The frontend proxy keeps the anonymous `br_session` cookie first-party, so there is no
cross-site CORS in the browser and no session token in local storage. The cookie is
`HttpOnly`, `SameSite=Lax`, 180 days, and `Secure` when `COOKIE_SECURE=true`.

**Why two services?** It keeps the Python extraction/validation core separate from the
UI and makes the evidence guarantees testable without a browser. It is also the
architecture promised in the Round 1 review.

### Project layout

```
backend/
  app/
    main.py            FastAPI app, cookie/session wiring, migrations on startup
    config.py          environment settings
    db.py              engine, SQLite pragmas, Alembic bootstrap
    models.py          11 SQLAlchemy tables
    schemas.py         Pydantic request/response validation
    serializers.py     API JSON contract
    session.py         anonymous session cookie
    ratelimit.py       in-process request limiting
    routers/           projects, clarify, money, brief, agent-run observability
    agents/
      prompts.py       versioned feature-prompt registry and system resolver
      graph.py         feature dependencies and execution modes
      specialists.py   extraction, evidence, clarification, conflict, scope,
                       deliverables, pricing, brief and quality agents
      orchestrator.py  stages, concurrency, validation plans, run persistence
      tools.py         registered deterministic tools
    services/
      rules.py         deterministic extractor, lexicon, missing-decision library
      evidence.py      quote validation, clause-level conditionals, semantic support
      ai.py            Adaption AI (GLM 5.3 Flash) & Gemini structured-output clients
      extraction.py    hybrid merge with evidence + semantic gates
      questions.py     question generation and per-field dedupe
      pricing.py       feature hints, essential/optional defaults
      knapsack.py      0/1 knapsack optimiser
      jobs.py          background analysis runner
      workspace.py     all state transitions, brief composition, conflicts
  alembic/             migrations 0001-0004
  tests/               226 tests
frontend/
  app/                 dashboard, project list, project workspace
  components/tabs/     overview, request, clarification, responses, costs, brief
  components/ui/       hand-written shadcn-style primitives (Radix + CVA)
  lib/api.ts           typed client for every endpoint
  lib/types.ts         payload contract mirrored from serializers.py
docs/                  evaluation, agentic verification, deployment, feature checklist, Round 2 report
```

---

## Data model

All money is stored as **integer paise** (`INR × 100`). Foreign keys cascade on delete.
SQLite runs with `journal_mode=WAL` and `foreign_keys=ON`.

| Table | Purpose |
| --- | --- |
| `sessions` | Anonymous browser session; no PII. |
| `projects` | Name, status, client budget, analysis state, last model used. |
| `request_snapshots` | Every verbatim request version. |
| `requirements` | Confirmed/unclear/missing/excluded findings with quote offsets, origin and supersession status. |
| `questions` | Prioritised clarification questions, answers, evidence quote and dismissal flag. |
| `client_responses` | Full reply text with sequence number. |
| `conflicts` | Old vs new values, both quotes, open/resolved state. |
| `scope_changes` | Add/remove proposals, price impact, individual decision, applied flag. |
| `pricing_features` | Feature estimates, essential/optional, included flag, reason, priority. |
| `brief_versions` | Draft + immutable approved snapshots with edited-field markers. |
| `deliverables` | Checklist items with client-confirmed/proposed origin and done flag. |

Each project belongs to exactly one session. A foreign project returns **404**, not 403,
so IDs cannot be enumerated.

---

## API

Interactive docs: `http://127.0.0.1:8000/api/docs` · OpenAPI JSON: `/api/openapi.json`.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Liveness, environment, whether AI is configured, model label. |
| `GET` | `/api/projects` | List this session's projects (search `?q=`). |
| `POST` | `/api/projects` | Create and analyse a project from `request_text`. |
| `POST` | `/api/projects/sample` | Create the official sample scenario. |
| `GET` | `/api/projects/{id}` | Full workspace payload. |
| `PATCH` | `/api/projects/{id}` | Rename / set client name. |
| `DELETE` | `/api/projects/{id}` | Delete the project and all children. |
| `POST` | `/api/projects/{id}/request` | Replace the request and re-analyse (old snapshot preserved). |
| `POST` | `/api/projects/{id}/reanalyze` | Re-run extraction on the current request. |
| `POST` | `/api/projects/{id}/responses` | Store a client reply, match answers, open conflicts/scope changes. |
| `POST` | `/api/projects/{id}/questions` | Add a manual question. |
| `PATCH` | `/api/questions/{id}` | Edit text/priority/dismiss; material edits clear a stale answer. |
| `DELETE` | `/api/questions/{id}` | Delete a question. |
| `POST` | `/api/conflicts/{id}/resolve` | `keep_previous` or `accept_new` (leave open = `later`). |
| `POST` | `/api/scope-changes/{id}/decision` | `yes`, `no`, `later`; applies only the approved change. |
| `PUT` | `/api/projects/{id}/budget` | Set or clear the client budget (integer rupees). |
| `POST` | `/api/projects/{id}/pricing` | Add a feature estimate. |
| `PATCH` | `/api/pricing/{id}` | Edit price/name/included/essential. |
| `POST` | `/api/projects/{id}/optimize` | Run the knapsack recommendation. |
| `PATCH` | `/api/projects/{id}/brief` | Edit brief sections; marks them as manual edits. |
| `POST` | `/api/projects/{id}/brief/refresh` | Rebuild the draft from current facts. |
| `POST` | `/api/projects/{id}/brief/approve` | Freeze an immutable approved version. |
| `GET` | `/api/projects/{id}/versions/{vid}` | Read a version snapshot. |
| `GET` | `/api/projects/{id}/versions/{vid}/compare` | Diff a version against the current draft. |
| `POST` | `/api/projects/{id}/versions/{vid}/restore` | Restore a version as the working draft. |
| `POST` | `/api/projects/{id}/deliverables` | Add a checklist item. |
| `PATCH` / `DELETE` | `/api/deliverables/{id}` | Tick or remove an item. |

Errors are JSON `{ "detail": "..." }`. Validation errors are `422`; conflicts and
illegal transitions are `409`; unknown or foreign resources are `404`.

---

## Run it locally

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # optional; defaults work for localhost
uvicorn app.main:app --reload --port 8000
```

Alembic runs automatically at startup. Health check: <http://127.0.0.1:8000/api/health>.

### Frontend

```bash
cd frontend
npm install
npm run dev                   # http://localhost:3000
```

Production:

```bash
npm run build
npm run start
```

Set `BACKEND_URL` if the API is not on `http://127.0.0.1:8000`. The `/api` rewrite is in
`frontend/next.config.mjs`.

### AI configuration (optional)

Select a provider in `backend/.env`. Keep API keys server-side and out of Git.

```bash
AI_PROVIDER=adaption
ADAPTION_API_KEY=...
ADAPTION_MODEL=glm-5.3-flash
ADAPTION_TIMEOUT_SECONDS=25
ADAPTION_MAX_OUTPUT_TOKENS=8192
```

To use Gemini instead:

```bash
AI_PROVIDER=gemini
GEMINI_API_KEY=...
GEMINI_MODEL=gemini-3.1-flash-lite
GEMINI_TIMEOUT_SECONDS=20
```

Restart the backend after editing these settings. Model availability depends on the
Adaption account. The integration uses Adaption's Chat Completions API with structured
JSON output and disables completion storage. Adaption requests are not automatically
retried, preventing duplicate credit usage after an uncertain response.

`/api/health` reports the selected provider, configured model and whether its key is
present and AI is enabled. This configuration check does not prove a successful AI
request; an analysis returning `diagnostic.ai_status: "ok"` does. Existing analyses
retain the model that produced them until reanalysis.

The current model was selected after a reproduced GLM timeout and live comparison.
See [AI reliability correction](docs/AI_RELIABILITY_FIX.md) for the measured results.

Without the selected provider's key, the deterministic engine produces the analysis.
AI findings pass the same evidence and semantic validation for both providers. Provider
errors fall back to rules and return `ai_status: "failed"`. Keys and raw upstream error
bodies are never included in those diagnostics.

---

## Tests

```bash
cd backend
source .venv/bin/activate
pytest -q
```

**226 tests pass** (agentic-engine run: 13 Dec 2026). Coverage includes:

- full official workflow: analysis → replies → scope decisions → conflict → optimisation → brief approval/compare/restore;
- exact-quote offsets and fabricated-quote rejection;
- negation, conditional, uncertainty and trailing-negation detection;
- 12 unseen requests across different domains (invariant: every claim has an exact quote);
- feature-gated missing decisions (no payments → no gateway question);
- budget formats (`40,000`, `50k`, `1.2 lakh`, `2 crore`, `₹1,50,000`);
- session isolation (foreign project → 404 for read, patch, delete, optimise);
- immutable approved briefs and conflict-safe answer application.

Frontend checks:

```bash
cd frontend
npx tsc --noEmit
npm run build
```

Details and honest limits: [`docs/EVALUATION.md`](docs/EVALUATION.md).

---

## Design decisions worth knowing

- **Deterministic first.** The rules engine is the guaranteed path. AI only adds
  findings that survive validation; it never decides a budget or applies a change.
- **No invented facts.** Missing decisions have no quotation. Unclear ones quote the
  exact vague wording. Confirmed claims are exact substrings; offsets make the
  evidence clickable.
- **Answers are facts, but conflicts are not resolved by guessing.** A matched answer
  becomes a confirmed requirement only after conflict detection; if the field has an
  open contradiction, the old fact is retained until the user chooses.
- **Scope changes are individual.** Yes / No / Review later per proposal. Accepting one
  never decides another.
- **Approved versions are immutable.** Later client messages update the draft, not the
  approved snapshot. Manual edits are flagged and block silent regeneration.
- **Money is integer paise.** No floats in pricing, totals or the optimiser.
- **No login.** Projects are tied to a browser cookie. The UI warns that clearing
  browser data can make projects unrecoverable.
- **404 for foreign projects.** Isolation is enforced server-side on every route.

## Honest limitations

- Projects are **browser-bound** (anonymous cookie). There is no account recovery.
- Production uses SQLite on a persistent Railway volume. Local development also uses SQLite. On an ephemeral host, the DB file (or a
  managed Postgres URL) must be on persistent storage. See
  [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).
- **Hybrid Adaption AI + deterministic fallback**: Adaption AI (`glm-5.3-flash`) is configured as the primary provider (migrated from Gemini to use available API credits). When the provider times out or is unavailable, the application discloses the fallback and runs the deterministic rules engine without faking AI output.
- Estimates are illustrative, editable starting points — not market quotes.
- No independent human feedback study or complete human-annotated F1 benchmark was run. The test suite measures invariants (quote validity, semantic gating, clause-level conditionals, isolation, and 1,000 randomized Knapsack comparisons).

## AI use and contribution

Kavuri Karthik is the named solo participant and supplied the product requirements and existing implementation. Development included assistance from Antigravity, Codex, and ChatGPT. The runtime app uses Adaption AI (`glm-5.3-flash`) when configured, and every AI output is independently verified against the source text by the deterministic evidence and semantic gates. See [`docs/ROUND2_REPORT.md`](docs/ROUND2_REPORT.md) for the full disclosure.


## Public links

- Live application: https://briefready-workspace.vercel.app/ (Vercel frontend + Railway backend)
- Source repository: https://github.com/karthik-kavuri/BriefReady

## Final independent audit

The latest code audit and its limits are in [Final audit](docs/FINAL_AUDIT.md). Submission materials are in [Submission pack](docs/SUBMISSION.md).

## Round 2 verification summary

The workspace uses a light Bento Intelligence design, a searchable command palette, resizable evidence panels, source highlighting, a Tiptap document editor, downloadable PDF brief export, and animated budget comparisons. Deferred scope proposals stay actionable. Request replacement preserves historical evidence and client answers. Optimizer recommendations apply through a single revision-checked backend operation.

Current results and limits are recorded in [Evaluation](docs/EVALUATION.md), the [agentic engine verification](docs/AGENTIC_ENGINE.md) and the [Round 2 report](docs/ROUND2_REPORT.md). The backend test suite passes **226 tests** alongside **1,000/1,000** randomized Knapsack comparisons, plus clean `next lint`, `tsc --noEmit`, and `next build` checks.

The final local audit used http://localhost:3001 with an isolated SQLite database and backend port 8001. The normal startup commands above use ports 3000 and 8000.

The second frontend pass adds Motion page and accordion transitions, a shared navigation indicator, Recharts clarification and feature-cost charts, requirement and question status filters, contextual tooltips and expandable saved versions. Charts and the rich-text editor load on demand to keep the first request screen responsive.
