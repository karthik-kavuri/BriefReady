# Evidence-driven suggestions — local verification

Implemented locally. No commits, pushes, deployments, notifications, default-model changes or `.env` edits.
The existing staged patch was compared byte-for-byte with the checkpoint taken before this work and remains unchanged.
Existing question-sharing controls and the restricted client workspace were preserved.

## Behaviour

- One permission-projected context service supplies the existing unified collaboration agent with the original/current request, active requirements and exclusions, answers, pending/accepted stakeholder reviews, approved/pending scope, discussions, comments, constraints, prices, private draft, published/approved snapshots, current plan and revision/reversal history.
- Clients receive only their authorized projection. Unshared requirements, the private original request, internal budget and private draft never enter a client suggestion prompt. Previously published documents and explicitly shared questions remain available within their existing permissions.
- Automatic answer generation covers every open shared question in batches of eight; there is no twenty-question truncation. Each batch retains the complete authorized context.
- Suggestions are generated and independently reviewed by the configured provider through the existing orchestrator. Evidence IDs, exact source quotations, current target IDs, confirmed task sources, phases, dependencies and dependency cycles are checked on the server. Invalid output receives focused repair; rejected workspace cards are retained privately and withheld from the interface.
- Labels distinguish supported facts, technical recommendations, choices requiring confirmation and additional scope. AI does not approve scope, set prices or overwrite approved snapshots.
- A persisted suggestion keeps its audience, generation revision, model, citations, source entities, edited draft and review/use/ignore state. Client submissions retain their originating suggestion and generation revision.
- Context/model/protocol changes invalidate old generations. Permissions are checked again after inference. Concurrent authoritative changes return a conflict rather than saving obsolete suggestions.
- Existing requirements, clarification/conflict, scope/cost, brief, planner/task and reversal interfaces contain the suggestions. Selecting an answer fills an editable field without submitting it. Question drafts remain private; scope drafts remain pending and unpriced. Brief/task suggestions open the existing editors.
- Manual task descriptions, completion state and existing editor content are preserved. Targeted task cards show proposed criteria and checklist steps before selection. Question components retain stable IDs, so updated question wording no longer remounts the editor or erases a draft.
- The frontend proxy allowance is five minutes, accommodating an observed 136-second evidence review.

## Automated checks

- Full backend suite: **324 passed**, two dependency deprecation warnings, **56.17 seconds**.
- **21 new suggestion regression tests**, including audience isolation, complete context, every-question batching, stale generations, permission revocation during review, exact quotations, focused repair, rejected-card isolation, private question drafts, pending scope, dependency cycles, preserved approved briefs/manual prices, ignored suggestions, edited-answer provenance and the provider's complete task-union contract.
- Frontend production build: passed. TypeScript checks: passed.
- Fresh databases migrated through `0015_evidence_suggestions` successfully. Production databases were not modified.
- One pre-existing asynchronous planner fixture can log a provider error after pytest teardown. It is separate from the passing assertions and is not counted as a real-provider check.

## Real provider checks

Provider: **Adaption**. Recorded model: **glm-5.3-flash**, unchanged. The inference and independent review stages recorded provider execution and model-call counts. These checks used isolated local databases and synthetic project records; provider responses were real, not mocks. Unit-provider fixtures are identified separately in the tests.

The endpoint artifacts contain parsed model proposals, final accepted suggestions, stage receipts and end-to-end timings. Cached receipts and deterministic fallback are not counted as new real-AI passes.

| Project / check | Result | Seconds |
| --- | --- | ---: |
| Clothing catalogue — clarification suggestions | Passed | 15.56 |
| Clothing catalogue — requirements/exclusions | Passed | 53.04 |
| School admissions — clarification suggestions | Passed | 20.10 |
| School admissions — requirements/upload exclusion | Passed | 55.28 |
| Conference website — clarification suggestions | Passed | 13.70 |
| Conference website — dates, pages and deferred language | Passed | 26.42 |
| Veterinary bookings — conflicting budgets | Passed | 20.40 |
| Veterinary bookings — accepted reminders supersede the original exclusion | Passed | 39.00 |
| Veterinary bookings — actual historical reversal and restoration review | Passed | 136.16 |

The six-endpoint replay produced accepted suggestions in **6/6** checks (median **23.26 seconds**). The three additional state checks passed **3/3**. No suggestion fallback was counted as an AI pass. The approved brief, unresolved budget conflict and prices remained unchanged by suggestion generation.

Development runs exposed mismatched/reformatted quotations, invalid descriptive labels, missing structured task drafts, and incomplete schema-union decoding. These were fixed at their first failing stages. Older run artifacts remain available rather than being represented as successful final output. Transient provider HTTP 429 responses were also observed during parallel development checks.

## Browser checks

- Chrome at a 390-pixel mobile viewport: automatic real-AI answer drafts, evidence display, selection/editing without submission, explicit reviewed submission, and no horizontal overflow.
- Desktop Chrome: relevant requirements cards; edited private question drafts with unchanged prices; brief suggestions preserving the existing manual document; task criteria/checklists preserving an unsaved manual description.
- Final refresh replay passed: changed shared question, stale-draft marking, preserved manual text, fresh suggestions, no automatic submission, and no mobile overflow or browser errors. See `refresh-browser.json` and `browser-summary.json`.
- Screenshots and browser results are stored alongside this report. These are local Chrome viewport tests, not physical-phone or production-deployment verification.

## Main implementation files

- `backend/app/services/suggestion_context.py`, `suggestions.py`
- `backend/app/agents/suggestion_contracts.py`, `collaboration_intelligence.py`
- `backend/app/suggestion_models.py`, `backend/alembic/versions/0015_evidence_suggestions.py`
- `backend/app/routers/suggestions.py`, `reviews.py`, `backend/app/serializers.py`, `main.py`
- `frontend/components/evidence-suggestions.tsx`, `collaboration/questions.tsx`, `collaboration/client-sections.tsx`
- `frontend/components/project-screen.tsx`, `planner-editor.tsx`, `tabs/brief.tsx`, `tabs/clarification.tsx`
- `frontend/app/projects/[id]/history/[[...section]]/page.tsx`, `frontend/lib/api.ts`, `types.ts`, `frontend/next.config.mjs`
- `backend/tests/test_evidence_suggestions.py`; existing collaboration/client/concurrency fixtures updated for independent review and stronger privacy
- `scripts/suggestions/verify_real_provider.py`, `verify_state_changes.py`

## Limits

AI/provider availability and latency remain external dependencies; invalid or unavailable generations expose a retry state and do not fabricate answers. The tested cases are representative, not an exhaustive proof of semantic correctness. The earlier six-endpoint replay and state checks were followed by targeted real-provider/browser verification of later task-contract and draft-preservation corrections. Production and physical-device testing were not performed.
