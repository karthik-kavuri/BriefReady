# Unified agentic engine - verification record

Date: 13 December 2026. Development branch: `feat/agentic-orchestration`.
Preserved Round 2 baseline: `d5a788b` (`master` / `origin/main` and
`feat/hybrid-pipeline` retain the submitted history).

This record covers the refactor from a feature-by-feature AI pipeline to one
centralized orchestrator with a versioned, feature-specific prompt registry. It
states what was measured and what was not. The product UI, tabs and interaction
patterns are the Round 2 UI; no separate agent dashboard, chatbot or activity
panel is shipped.

## One engine, one authority

```mermaid
flowchart TD
  U[Client request / reply / optimize / share] --> O[AgentOrchestrator]
  O --> C[Session-scoped AgentContext]
  C --> P[Prompt registry: feature prompt + schema + validation contract]
  C --> T[Deterministic tools: rules, evidence, pricing, knapsack, questions]
  O --> A1[RequirementExtractionAgent]
  O --> A2[EvidenceVerificationAgent]
  O --> A3[ClarificationAgent]
  O --> A4[ConflictResolutionAgent]
  O --> A5[ScopeManagementAgent]
  O --> A6[DeliverablesChecklistAgent]
  O --> A7[BudgetIntelligenceAgent]
  O --> A8[BriefGenerationAgent]
  O --> A9[QualityReviewAgent]
  A1 --> V[Schema + exact-quote + semantic gates]
  T --> V
  V --> S[OrchestratorState validated plans]
  S --> W[workspace.py: the only state writer]
  W --> DB[(SQLite /data)]
  DB --> UI[Existing BriefReady tabs]
```

- The orchestrator plans stages per intent, runs independent agents concurrently,
  groups dependent work, and reuses validated upstream results instead of
  re-calling the model.
- Agents never write project rows. They return validated plans in
  `OrchestratorState`; `workspace.py` applies those plans with the existing
  deterministic rules, pricing, knapsack, brief composer and scope guards.
- Original requests remain immutable snapshots. Approved versions remain
  immutable. Manual prices, approved decisions, edited brief fields and checklist
  completion are preserved.
- Excluded, conditional and pending items never enter confirmed requirements,
  deliverables, totals or approved brief sections.
- A model failure falls back to deterministic output and is never presented as a
  successful AI analysis. The product surfaces only a generic "review may have
  missed details" warning; provider, model, fallback and agent details stay
  internal. Sharing is blocked when the review is unavailable or invalid.

The backend keeps an internal agent-run/step record for tests and operations.
There is no agent-run or SSE HTTP endpoint, no AI status/diagnostic in API
payloads, and no product screen for AI activity. The frontend is the Round 2
tabbed workspace.

## Feature-to-prompt trace

Every model call resolves its system instruction through
`system_prompt_for(feature_key)`. No `_call_provider` call carries an inline
system prompt; a static AST test enforces this. The registry lives in
`backend/app/agents/prompts.py`; feature dependencies live in
`backend/app/agents/graph.py`.

| Feature | Prompt ID | Agent / execution | Model or deterministic tool | Validated output | Destination in the existing UI |
| --- | --- | --- | --- | --- | --- |
| Request intake | `request_intake_validation` | separate serial `IntakePipeline` before the orchestrator | AI classifier when configured; deterministic `intake.assess` only when AI is absent or fails | `valid`, `insufficient` or `invalid` with client-facing reason | Request form error; no brief is created |
| Confirmed requirements | `confirmed_requirements` | `RequirementExtractionAgent` (grouped) | AI structured JSON | `requirements[]` with exact quote, offsets, category | Request, Overview, Brief |
| Unclear requirements | `unclear_requirements` | `RequirementExtractionAgent` + `QualityReviewAgent` | AI, grouped; bounded second review only for flagged items | `category="unclear"` plus reviewed statement | Request evidence, Clarification, Brief |
| Excluded / deferred scope | `excluded_requirements` | `RequirementExtractionAgent` | AI, grouped | `category="excluded"` / `intent="defer"` with quote | Request, Requirements, Scope decisions |
| Missing decisions | `missing_decisions` | Extraction + `ClarificationAgent` | `rules._missing` (deterministic) | gap records, feature-gated | Clarification questions |
| Evidence verification | `evidence_verification` | `EvidenceVerificationAgent` | `extraction.validate_model_findings`, `evidence.*` | exact quote, offsets, support and date checks | Request evidence |
| Deliverables checklist | `deliverables_checklist` | `DeliverablesChecklistAgent` | confirmed features with quotes | `titles[]` | Deliverables tab |
| Clarification questions | `clarification_questions` | `ClarificationAgent` | AI review over deterministic candidates | `question_reviews` keep/rewrite/drop/duplicate/already-answered; added questions | Clarification tab |
| Client response matching | `client_response_matching` | `ClarificationAgent` + extraction bundle | AI review; exact reply quote required | question answered/declined/still-open | Responses, Clarification |
| Conflict detection | `conflict_detection` | `ConflictResolutionAgent` | deterministic comparison | `detected[]` with previous/new values and quotes | Conflicts panel |
| Scope change intelligence | `scope_change_intelligence` | `ScopeManagementAgent` + workspace guard | deterministic scope intent | proposed add/remove/modify, pending decision | Scope change cards |
| Feature cost estimation | `feature_cost_estimation` | `BudgetIntelligenceAgent` | `pricing.hint_for` | integer-paise pricing plan | Costs tab |
| Feature priority recommendation | `feature_priority_recommendation` | `BudgetIntelligenceAgent` | deterministic priority/essential defaults | priority 1..5, essential flag | Costs tab |
| Budget optimization | `budget_optimization` | `BudgetIntelligenceAgent` | `knapsack.optimize` | `OptimizeResult` | Costs recommendation |
| Project brief generation | `project_brief_generation` | `BriefGenerationAgent` + `workspace.compose_brief` | deterministic composer | brief sections | Brief tab |
| Project brief regeneration | `project_brief_regeneration` | `BriefGenerationAgent` | deterministic composer, edit-aware | refreshed sections | Brief refresh |
| Brief consistency review | `brief_consistency_review` | `QualityReviewAgent` | AI | `{approved, feedback}` | Copy / PDF / share gate |
| Version comparison | `version_comparison` | `BriefGenerationAgent` | deterministic diff | diff + summary | Version compare |
| Final quality review | `final_quality_review` | `QualityReviewAgent` | AI, at most one bounded pass | reviewed flagged IDs and exact quotes | Findings/questions; no separate screen |

Grouped extraction is deliberate. Confirmed, unclear, excluded and missing
decisions are related outputs of one evidence-validated extraction call; each
still has its own prompt-registry entry, output contract and destination. This
is the allowed "grouped" execution mode, not a second pipeline.

## Execution paths

| Intent | Stages |
| --- | --- |
| Analyze / reanalyze | intake gate → extraction → evidence verification → quality review → clarification + budget + deliverables (concurrent) → brief |
| Process reply | extraction → evidence verification → quality review → conflict + scope + clarification (concurrent) → brief |
| Optimize budget | budget intelligence → quality guard |
| Refresh / compare | brief generation → quality guard |
| Share review | quality review |

Bounds: the serial intake pipeline makes at most one model call before the
orchestrator starts; the orchestrator itself makes at most 3 model calls per run,
across 10 agent steps, with a 120-second provider timeout. SQLite rows for a run
are written after model calls, so the database writer lock is not held while
waiting on the provider. Background jobs remain an internal execution facility;
no job or agent activity is returned to clients.

## Verification

### Automated tests

`backend/.venv/bin/python -m pytest -q` → **237 passed, 0 failed**, two
test-client dependency deprecation warnings. The new tests include:

- prompt-registry completeness, AST enforcement that every AI call (including
  the separate serial intake pipeline) uses the registry, and
  feature-graph/agent consistency;
- serial intake rejection of greetings, small talk and topics with no
  analysable work, with no project created and the previous brief preserved on
  re-edit;
- validated agent output populating the existing Clarification UI;
- production analysis bypassing the legacy `extraction.analyze` pipeline;
- reply-flow traceability through conflict/scope/clarification agents;
- fallback accounting, session isolation, internal run history and background jobs;
- existing evidence, scope, money, checklist, version and isolation regressions.

TypeScript (`tsc --noEmit`), ESLint and `next build` pass on the restored
frontend.

### Old vs new on identical mocked cases

`scripts/bench_agentic_architectures.py` mocks the provider transport and runs
three request analyses plus one approved-reply scenario against both checkouts.
`scripts/compare_agentic_architectures.py` compares normalized user-visible
output. Three runs per architecture; the table shows per-case medians.

| Case | Baseline calls | New calls | Baseline median | New median | Output |
| --- | ---: | ---: | ---: | ---: | --- |
| Bakery website (conditional checkout) | 3 | 2 | 34.6 ms | 32.0 ms | identical |
| Clothing store (payments, exclusion) | 2 | 2 | 10.4 ms | 13.0 ms | identical |
| Bilingual restaurant (hosting) | 2 | 2 | 7.7 ms | 10.7 ms | identical |
| Approved bakery reply (budget change + checkout) | 3 | 2 | 11.1 ms | 14.6 ms | identical |
| **Suite total** | **10** | **8** | **63.8 ms** | **70.3 ms** | **4/4 identical** |

- **API calls: 10 → 8 (-20%)** across these four cases. Each analysis and the
  reply use one fewer call: the new engine skips the baseline's unconditional
  unclear-review call for an explicitly conditional item, and does not repeat
  question matching in the reply path.
- **Accuracy:** normalized requirements, questions, pricing, deliverables,
  totals, exclusions, conflicts and pending scope decisions were identical in
  all four cases. This is output parity on mocked provider input, not a semantic
  F1 claim. The existing 30/30 developer-authored focal classification labels
  still pass; full precision/recall/F1 remain unmeasured.
- **Reliability:** scope changes stay pending, totals are unchanged until
  approval, conflicts stay open, conditional checkout remains unclear, and the
  excluded Google-login item never becomes a deliverable in both architectures.
- **Latency:** the mocked suite median rises by **6.5 ms (+10.2%)**. This is
  local orchestration overhead (context construction, agent coordination, run
  persistence) with no network wait; one case is faster. Live provider latency
  was not measurable in this environment because no `GEMINI_API_KEY` was
  available and no billable calls were made.

The single-run example printed by the comparison script after the committed
change was 8 calls / 64.2 ms new versus 10 calls / 60.2 ms baseline. The medians
above are the values used in this record.

### What was not verified

- No live provider accuracy or end-to-end latency measurement on this branch.
  The recorded Round 2 live Adaption sample still describes the preserved
  baseline, not the new orchestration overhead.
- No public deployment of this branch: no backend host or persistent database
  credentials were available, and the Docker CLI is absent.
- Provider limits, account credit and production rate behavior remain unknown.
- The parity probe uses five fixed mocked scenarios; it does not establish
  accuracy on arbitrary client requests.

## Reproduce

```sh
cd backend
. .venv/bin/activate
pytest -q

cd ..
backend/.venv/bin/python scripts/bench_agentic_architectures.py \
  --backend backend --db /tmp/br_new.db --out /tmp/br_new.json
git worktree add /tmp/briefready-baseline d5a788b
backend/.venv/bin/python scripts/bench_agentic_architectures.py \
  --backend /tmp/briefready-baseline/backend --db /tmp/br_base.db --out /tmp/br_base.json
python3 scripts/compare_agentic_architectures.py /tmp/br_new.json /tmp/br_base.json

cd frontend
npm run typecheck
npm run lint
npm run build
```

The probes use `httpx.MockTransport`-style fake clients and scratch SQLite
files. They do not call or bill a model provider.
