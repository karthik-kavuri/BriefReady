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
  F --> R[Deterministic rules]
  F --> A[Adaption: GLM 5.3 Flash]
  A --> V[Schema, exact evidence and semantic gates]
  R --> V
  V --> W[Questions, scope decisions and editable draft]
  W --> D[(SQLite /data persistent volume)]
  D --> S[Immutable approved snapshots]
```

AI is additive. Original messages remain immutable source snapshots. Prompt-control
sentences are masked without shifting source offsets. AI output passes Pydantic,
exact substring recovery, conservative lexical support, clause-level negation,
conditional and uncertainty gates before joining deterministic findings.
These are bounded safeguards, not a general natural-language entailment proof.

External inference happens before database writes are flushed, avoiding a writer
lock during model waits. Adaption requests have a 25-second configured timeout,
low reasoning, structured JSON, an 8,192-token ceiling and no automatic billable retry.
Errors disclose rules fallback. API keys remain server-side. Account credit balance
was not available through the audited product API.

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

Foreign keys cascade on project deletion. SQLite WAL and a five-second busy timeout
are configured. Additive migrations `0001_initial` and `0002_response_evidence`
retain existing records. Approved versions serialize scope, deliverables, budget
and approval details; later responses modify only the working state.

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
