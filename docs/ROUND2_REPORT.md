# Round 2 report — BriefReady

Solo participant: **Kavuri Karthik** (Team Nexus).
Round 2 window: implementation and verification of the Round 1 design.

---

## 1. What was promised vs what shipped

| Round 1 promise | Round 2 reality |
| --- | --- |
| Paste → Confirmed/Unclear/Missing with quotes | Shipped. Exact substring + offsets for every evidence-bearing item; missing decisions have no quote by design. |
| Smart clarification checklist | Shipped. Findings generate prioritised questions; edits/priority/hide/delete/copy; answers are matched back with their evidence. |
| Response history | Shipped. Full replies stored separately from requests and brief versions; answers and scope decisions link to the response that caused them. |
| Individual scope decisions | Shipped. Add/remove proposals each need Yes / No / Review later; nothing auto-applies. |
| Conflict handling | Shipped and broadened. Budget, deadline and payment-provider contradictions open a conflict; the old fact is retained until resolved. |
| Editable brief + deliverables checklist | Shipped. Manual edits are marked; unconfirmed items stay "To be confirmed"; checklist separates client-confirmed from proposed. |
| Immutable approved versions | Shipped. Approve freezes a snapshot; later replies only update the draft; compare/restore available. |
| 0/1 knapsack optimiser | Shipped. Essential reserved, optional selected by priority value, deterministic tie-breaks, explicit Apply. |
| AI validation pipeline | Shipped. Evidence gate + semantic gate; AI can only add verified items; provider failure falls back to rules and reports it honestly. |
| Next.js + FastAPI + SQLite + migrations | Shipped. Alembic migration, WAL, foreign keys, integer paise. |
| Privacy and password-free access | Shipped differently. No login; anonymous HttpOnly session, server-side isolation, warning before pasting secrets. Automatic secret redaction was **not** added because redacting the source would break the evidence guarantee — the warning and explicit non-storage of credentials are the safer trade-off. |
| 30-case labelled benchmark, 3-user study | **Not done.** Replaced honestly with a 69-test invariant suite and 12 unseen-domain extraction cases. No fabricated F1 or satisfaction numbers. |
| Public deployed link | **Not done.** No host credentials. Docker and Render/Vercel steps are documented; local production build is verified. |

### Additions beyond the plan

- **Overview tab** with confirmed/unclear/missing counts, project health, key facts and next action.
- **Session proxy**: the Next `/api` rewrite keeps the cookie first-party; no CORS in the browser.
- **Same-field question dedupe** and **contextual question wording** ("You said 'quickly'…").
- **Deliverable-list handling**: "deliverables should include…" is treated as clarification; an explicit "Add X" still requires a decision.
- **Question retirement**: accepting removal of the admin dashboard hides the admin-scope question it created.
- **Version compare/restore** and stale-draft protection for manual edits.
- **Docker packaging** (`Dockerfile` ×2, `docker-compose.yml`) with a persistent volume.
- **Engine provenance**: the exact analysis model (or `rules-engine`) is stored and shown.

---

## 2. Verification performed

- `pytest -q`: **69 passed** (10 Dec 2026).
- `npx tsc --noEmit`: clean.
- `npm run build`: production build succeeds (5 routes).
- Browser smoke test: paste → analyse → click through Request/Clarification/Costs/Brief; response processing; Yes/No/Later; budget conflict; optimiser apply; brief approval.
- API-level full scenario on a fresh project: answers updated the brief (budget, deadline, content, hosting), conflict held the old budget until accepted, optimiser selected features under budget.
- Session isolation: second client gets `404` for read/patch/delete/optimise.
- Evidence: 28/28 evidence-bearing claims on 12 unseen requests had exact quotes and correct offsets.

Not verified: live Gemini calls (no key), public deployment, physical mobile devices, load behaviour.

---

## 3. Three improvements for Round 3

1. **Measure quality, not just invariants.** Build a 30–50 case human-labelled set across negation, conditionals, conflicts, non-English/transliterated requests and deliverable lists. Report exact-quote precision/recall, extraction F1 by field, AI acceptance/rejection rates and time-to-brief. Store per-response model/attempt metadata instead of only the latest project-level model.
2. **Make persistence and delivery production-grade.** Move to Postgres (or a disk-backed host), add automated backups, deploy the frontend + API, add Playwright end-to-end tests and CI, and verify restore after redeploy. Add an uptime/health probe and structured request logs without client text.
3. **Close the loop with the client.** Add a shareable, capability-scoped approval link (read the brief, answer questions, approve), an audit log of who changed what, retention/deletion controls, and optional redaction for pasted secrets. Explore team collaboration and export formats after the solo workflow is measured.

---

## 4. Individual contribution and AI disclosure

**Individual contribution (solo):** product decisions, schema and migration, backend
services (rules, evidence, hybrid merge, questions, pricing, knapsack, conflicts,
versions), API design, all frontend screens and components, visual design, tests,
browser verification and documentation.

**AI assistance:** an AI coding assistant was used inside the build environment for
implementation support, code review and documentation drafting. Every change was run
against the test suite and reviewed before being kept. The runtime application calls
Gemini only when an operator supplies `GEMINI_API_KEY`; its output is never trusted
directly — quotes must exist verbatim in the source and negation/conditional wording can
only downgrade a claim. If Gemini is unavailable, the deterministic engine completes the
request and the API reports the failure rather than fabricating a result.

No screenshots, test results, commit history, user feedback or deployment links were
fabricated for this report.
