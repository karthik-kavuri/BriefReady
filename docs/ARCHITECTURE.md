# Architecture and implementation

BriefReady retains Next.js 15.5.29 / React 19 / TypeScript / Tailwind on Vercel,
FastAPI / Pydantic / SQLAlchemy / Alembic on Railway, and SQLite on `/data`.
The anonymous `br_session` cookie is first-party through the Next.js `/api` rewrite,
HttpOnly, SameSite=Lax, Secure in production and valid for 180 days.
Every project and child resource is authorized against its owning session.

```mermaid
flowchart LR
  B[Browser: no login] --> N[Next.js on Vercel]
  N -->|same-origin API proxy| F[FastAPI on Railway]
  F --> O[Agent orchestrator + prompt registry]
  O --> R[Deterministic tools]
  O --> A[Adaption: GLM 5.3 Flash]
  A --> V[Schema, exact evidence and semantic gates]
  R --> V
  V --> W[Validated plans applied by workspace.py]
  W --> D[(SQLite /data persistent volume)]
  D --> S[Immutable approved snapshots]
```

AI is additive. Original messages remain immutable source snapshots. Prompt-control
sentences are masked without shifting source offsets. AI output passes Pydantic,
exact substring recovery, conservative lexical support, clause-level negation,
conditional and uncertainty gates before joining deterministic findings.
These are bounded safeguards, not a general natural-language entailment proof.

External inference happens before database writes are flushed, avoiding a writer
lock during model waits. Adaption requests have a 120-second configured timeout,
low reasoning, structured JSON, an 8,192-token ceiling and no automatic billable retry.
Errors disclose rules fallback. API keys remain server-side. Account credit balance
was not available through the audited product API.

## Agentic orchestration

One `AgentOrchestrator` plans the work for each intent, builds a session-scoped
`AgentContext`, runs independent agents concurrently and dependent agents in
sequence, and records validated plans in `OrchestratorState`. Request analysis
starts with a separate serial pipeline: `app/agents/intake_pipeline.py` owns a
dedicated GenAI intake call and returns an accept/reject verdict before the
orchestrator starts. When a provider is configured, the model is the primary
classifier for every request; deterministic rules are the primary path only when
AI is absent. A provider failure falls back to those deterministic rules, so a
plausible request is not turned away. Rejections stop the chain; accepted text
then enters the orchestrator's parallel stages. The feature prompt
registry (`app/agents/prompts.py`) is the only source of model-facing system
instructions; `system_prompt_for(feature_key)` is used by every provider call.
The feature graph (`app/agents/graph.py`) records dependencies and execution
modes (independent, grouped, reuse).

Agents do not write project rows. `workspace.py` remains the single state writer:
it applies validated findings, question updates, conflicts, scope proposals,
pricing plans, deliverables and brief sections using the existing deterministic
rules. Excluded, conditional and pending items never become confirmed
requirements, deliverables or costs. Scope changes require an individual
decision; approved versions and manual edits are never overwritten. A failed
model call falls back to deterministic output and only a generic review warning
is surfaced.

The run history (`agent_runs`, `agent_steps`) is internal for tests and
operations. No agent-run, SSE, job or diagnostic endpoint is exposed, and the
frontend remains the Round 2 tabbed workspace. See
[agentic verification](AGENTIC_ENGINE.md) for the feature-by-feature trace and
old-vs-new measurements.

## Database schema

| Table | Stored responsibility |
| --- | --- |
| sessions | Opaque anonymous session token and timestamps |
| projects | Owner, name, budget, workflow and analysis state |
| request_snapshots | Immutable original request versions |
| requirements | Field, classification, exact quote/offset, source, active/superseded status |
| questions | Text, 1–5 priority, answer, source evidence and status |
| client_responses | Subsequent messages, sequence, timestamp and retained analysis |
| conflicts | Previous/new values, evidence and explicit resolution |
| scope_changes | Addition/removal/modification, independent decision, applied price delta |
| pricing_features | Integer paise estimates, essential/optional, priority and inclusion |
| brief_versions | Draft sections, manual edit flags, immutable approval metadata |
| deliverables | Checklist text, confirmed/proposed origin and delivery completion |
| analysis_jobs | Background analysis request, status and result reference |
| agent_runs / agent_steps | Orchestrator run summary and per-agent trace for tests and operations |

Foreign keys cascade on project deletion. SQLite WAL and a five-second busy timeout
are configured. Additive migrations `0001_initial`, `0002_response_evidence`,
`0003_analysis_jobs` and `0004_agent_runs` retain existing records. Approved
versions serialize scope, deliverables, budget and approval details; later
responses modify only the working state.

## Optimizer

Reserve all essential costs E. Remaining capacity C = budget - E. For optional
item i, integer cost c_i and priority v_i in 1..5, let D_i(v) be the minimum cost
achieving priority v from the first i items:

`D_i(v) = min(D_(i-1)(v), D_(i-1)(v-v_i) + c_i)`.

Use descending value iteration, integer paise and a bitmask reconstruction.
Choose highest reachable priority with cost <= C, then lowest cost, fewest items,
and alphabetical names. At most 60 optional entries. The numeric DP has O(nV)
states/time and O(V) state memory, V <= 5n. Python tie comparisons and stored
bitmasks add work proportional to n; these are not unit-cost unbounded integers.
Zero-cost options are eligible at zero budget. Essentials are never removed.
The API returns a recommendation; application requires explicit approval and an
unchanged pricing revision. This changes estimate inclusion, not confirmed scope.

A helper performs dependency adjustments after the independent DP. It verifies
remaining prerequisites but does not establish global dependency-constrained
optimality. Project dependency graph authoring is future work.

## UI and APIs

Motion respects reduced motion; Recharts reads actual project totals; Radix provides
modal/tooltip foundations. Tiptap edits a safely rendered rich document. pdfmake is
loaded on demand for actual PDF downloads. No third-party UI template was copied;
handwritten primitives use established Radix/CVA patterns. See [API](API.md),
[dependencies and attribution](ATTRIBUTION.md), and [deployment](DEPLOYMENT.md).
