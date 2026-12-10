# Feature checklist — Round 2

Status legend: **Done**, **Partial**, **Not done**.

## Mandatory core workflow

| Requirement | Status | Where |
| --- | --- | --- |
| Paste an arbitrary client request | Done | Dashboard paste box; `POST /api/projects` |
| Store the request verbatim | Done | `request_snapshots`; original text always rendered |
| Mark each item Confirmed / Unclear / Missing | Done | Request tab; `requirements.category` |
| Keep exact quotations for confirmed/unclear items | Done | `quote_start`/`quote_end`; evidence gate rejects non-substrings |
| No quotation for truly missing decisions | Done | Missing rows have `quote = ""` and `start = -1` |
| Editable brief | Done | Brief tab; section editing with `edited_fields` markers |
| Deliverables checklist | Done | Brief tab; add/tick/remove; client-confirmed vs proposed |
| Prioritised clarification questions | Done | 1–5 priority, editable, hide/delete, copy unanswered |
| Copyable questions | Done | "Copy unanswered" and per-question copy |
| Unresolved fields shown as "To be confirmed" | Done | Brief composition and overview |
| Project isolation without login | Done | Anonymous `br_session`; every route scoped by session; foreign → 404 |
| Persistence across refresh | Done | SQLite; session cookie 180 days |
| Browser-bound warning | Done | Sidebar notice on every project page |

## Three innovations

| Requirement | Status | Notes |
| --- | --- | --- |
| Evidence-locked extraction | Done | Exact substring + offsets, negation/conditional/uncertain downgrade, feature-gated missing library |
| Adaptive clarification | Done | Questions derived from findings; replied answers become confirmed requirements; same-field dedupe |
| Response history and conflict detection | Done | Full reply stored; conflicts never auto-applied; old fact retained until resolved |
| Individual scope-change decisions | Done | Yes / No / Review later per change; no bulk apply |
| Approved brief versions immutable | Done | Snapshots; later messages only touch the draft |
| 0/1 knapsack budget optimisation | Done | Priority-value DP, essential reserved, deterministic tie-break, proposal + explicit Apply |
| Exact model recorded | Done | `projects.last_model`; shown in Request tab ("Engine: …") |

## Technical depth / reliability

| Requirement | Status | Notes |
| --- | --- | --- |
| Python + FastAPI + Pydantic | Done | Typed request schemas; JSON error contract |
| SQLAlchemy + SQLite + migrations | Done | Alembic `0001_initial_schema`; runs at startup |
| Foreign keys + transactional updates | Done | `PRAGMA foreign_keys=ON`; service-layer commits per transition |
| Integer money | Done | Paise everywhere; no float pricing |
| Gemini structured JSON | Done (untested live) | Schema-constrained output; server-side key; retries on 429/5xx |
| Deterministic fallback | Done | Rules-only mode when no key or provider failure; `ai_status` reported |
| Evidence + semantic validation of AI | Done | Invalid quote rejected; negation/conditional gate |
| Session security | Done | HttpOnly, SameSite=Lax, Secure flag via env; 404 isolation |
| Input limits and rate limiting | Done | 8,000 char request cap; 12,000 char AI cap; 40 req/min |
| Safe rendering | Done | React escapes text; no `dangerouslySetInnerHTML` |
| Delete project / responses / questions | Done | Owner-scoped DELETE routes |
| Documentation | Done | README, deployment, evaluation, this checklist, Round 2 report |
| Deployed public URL | **Not done** | No hosting credentials were provided. Local build is verified; see `docs/DEPLOYMENT.md`. |
| Public repository with real history | **Partial** | Local git history is being committed; no remote was created in this environment. |

## Usability

| Requirement | Status | Notes |
| --- | --- | --- |
| Premium dark SaaS interface | Done | Original design; no copied assets |
| Responsive layout | Done | Sidebar collapses; grids/filters wrap; tab bar wraps below 1024 px |
| Keyboard + screen-reader basics | Partial | Semantic buttons, labels, `aria-current`, `aria-expanded`, `aria-pressed`; no full audit |
| Empty / loading / error states | Done | Skeletons, disabled buttons, toasts, inline alerts |
| Mobile-width review | Partial | Verified by resizing; no physical-device test |
| Toast feedback | Done | Every mutation reports success/error |

## Honesty constraints

- No fabricated screenshots: the screenshot in `README.md` is a real capture of the local build.
- No fabricated test results: numbers in `docs/EVALUATION.md` come from `pytest` on this machine.
- No fabricated commit history or user feedback.
- Credentials are read from environment variables and never exposed to the client or logs.

## Unfinished / known gaps

1. Deployment requires a persistent disk or managed database; no host credentials were available.
2. Gemini was not live-tested without an API key.
3. No human-labelled F1 evaluation or user study yet.
4. In-memory rate limiting resets on restart and is per process.
5. Rules-only extraction misses some implicit features (the AI path is intended to add them, under evidence checks).
