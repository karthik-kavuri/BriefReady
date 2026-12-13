# Final feature checklist

13 December 2026. Test evidence and limits: [Evaluation](EVALUATION.md).
Agentic traceability: [Unified agentic engine](AGENTIC_ENGINE.md).

| Area | Status | Verified behavior |
| --- | --- | --- |
| Unified agentic engine | Implemented | One orchestrator, feature-prompt registry, concurrent/grouped agents, validated plans applied by `workspace.py`; no separate agent UI |
| Request intake | Implemented | Separate serial GenAI intake pipeline runs before the parallel orchestrator stages; AI is the primary classifier when configured, deterministic rules apply only when it is absent, and greetings or topics with no analysable work return 422 before a brief exists |
| No-login core workflow | Implemented | Paste, genuine analysis, original text, immediate editable brief |
| Editable example | Implemented | Homepage sample fills input; user can edit and run real analysis |
| Requirement review | Implemented | Confirmed/Unclear/Missing/Excluded, exact quotes, offsets, search/highlighting |
| Semantic safeguards | Implemented, bounded | Schema, conservative lexical support, negation, conditional and uncertainty gates |
| Arbitrary domains | Implemented, bounded | AI domain extraction plus explicit-objective fallback; unusual wording may be missed |
| Project management | Implemented | Create, rename, switch, search, confirmation before deletion, refresh persistence |
| Anonymous isolation | Verified | Project and child authorization enforced on backend |
| Clarification | Implemented | Priority, related decision, add/edit/delete, answer/source, search, expand/collapse, copy |
| Client replies | Implemented | Evidence-backed matching, proposed changes, conflicts and newly identified questions |
| Scope intelligence | Implemented | Independent Yes/No/Later, additions/removals and explicit future-phase deferrals |
| Response history | Implemented | Subsequent messages only, timestamps, answers, proposals, decisions and applied deltas |
| Editable estimates | Implemented | INR prices, essential/optional, priority, inclusion, search and actual-data charts |
| Knapsack | Verified | Independent DP, integer money, stable ties, free options, revision-checked manual application |
| Brief and checklist | Implemented | Section/rich-text edits, copying, proposed vs confirmed checklist, delivery-only ticks |
| PDF export | Implemented | Direct pdfmake download, proposal styling; native print remains available |
| Approved versions | Verified | Immutable snapshots, preview, copy, PDF, compare and restore into working draft |
| Responsive UI | Verified sample | Eight views at five measured CSS widths; no document overflow in 40 cases |
| Accessibility | Partial | Labels, skip link, keyboard commands, Radix dialogs, reduced motion; full WCAG/assistive-device audit pending |
| Security | Verified sample | Backend keys, input limits, safe rendering, ownership tests, dependency scans; no pen-test claim |
| Persistent deployment | Verified | Vercel + Railway SQLite volume, pre-redeploy fixture retained |
| Public website/repository | Verified | Existing public URLs return 200 without sign-in |
| Full extraction F1 | Unverified | No independently annotated complete dataset |
| Genuine human feedback | Unavailable | Agent testing is not represented as user feedback |
| Dependency graph | Planned Round 3 | Helper adjusts dependencies after DP; no graph authoring or global constrained optimum claim |
| Test traceability | Implemented for agentic features | Prompt ID → agent → schema → validator → destination UI, with registry/agent tests; full client requirements-to-tests matrix remains future work |
| Multi-scenario simulator | Planned Round 3 | Saved alternatives without changing current scope |
