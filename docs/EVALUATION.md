# Verification results

Reviewed on 11 December 2026 using the existing project and an isolated test database.

## Automated checks

- Backend suite completed with **143 passing tests** (`pytest -q`, 0.87s).
- **500 / 500** randomized 0/1 Knapsack vs brute-force optimal comparisons passed, including zero-budget + zero-cost optional feature edge cases.
- TypeScript type checking (`tsc --noEmit`), ESLint (`next lint`), and Next.js production build (`next build`) completed with zero errors or warnings.
- Source whitespace validation completed successfully.
- Alembic upgraded a database from revision `0001_initial` to `0002_response_evidence`. Fresh database creation is exercised by the API test suite.

The suite includes 30 authored requests with one focal expected classification each. All 30 focal labels and their source quotation invariants pass. These are developer-authored regression labels. They do not provide a complete human annotation of each request and do not establish overall extraction precision, recall or F1.

New regression coverage includes preserving original quotations and later answers after request replacement, immutable rich-text approval snapshots, manual-edit protection, deferred scope visibility in statistics and briefs, actual accepted-change cost deltas, preventing duplicate scope application, deterministic optimizer tie-breaking, atomic optimizer application, stale recommendation rejection and preventing unrelated replies from reopening an answered deadline.

## Browser checks

The local browser exercise covered the following flow using genuine backend requests.

1. Paste and analyze the supplied e-commerce scenario.
2. Open the immediate draft before answering questions.
3. Select a requirement and verify its phrase is highlighted in the source.
4. Open the rich-text editor, add a manual note and save it.
5. Process the first client reply and verify five answered questions.
6. Process additions and removal proposals independently. Reject dashboard removal, defer tracking and accept Google login.
7. Verify the deferred tracking proposal remains visible and actionable.
8. Process the revised budget and inspect both supporting quotations.
9. Accept the new budget of INR 35,000.
10. Generate a recommendation of INR 34,000, apply it and verify INR 1,000 remains.
11. Use command search and keyboard navigation to open a project.
12. Inspect the mobile request layout. The observed document width equals the viewport width, with no horizontal document overflow.
13. Restart the review API and verify stored projects remain accessible in the same anonymous session.

Desktop and mobile screenshots in `docs/screenshots/` are captures of the running application. The review environment uses localhost port 3001 and an isolated SQLite file. Browser state from early test runs can contain questions generated before the subsequent deduplication fix. The final API regression suite verifies that fix.

## Adaption AI verification

BriefReady uses **Adaption AI (`glm-5.2`)** as the primary configured provider (migrated from Gemini to utilize available API credits). During live verification on 11 December 2026, `GET /api/health` on both local and deployed (`https://briefready-workspace.vercel.app/api/health`) instances reported `"ai_configured": true, "ai_provider": "adaption", "model": "glm-5.2"`. Live extraction calls to `api.prod.adaptionlabs.ai` timed out (`ReadTimeout`), and the backend cleanly fell back to the deterministic rules engine without faking AI output. The default `ADAPTION_TIMEOUT_SECONDS` was reduced from `75` to `25` so upstream timeouts fall back before proxy limits.

Provider errors never produce fabricated AI output. The application returns its actual rules-based analysis and identifies that engine. A proxy timeout allowance accommodates operator-configured upstream timeouts.

## Measurements still outstanding

- Full extraction F1 against independently annotated requirements.
- Unsupported semantic confirmation rate across an independently reviewed dataset.
- Median end-to-end analysis latency on a deployed service.
- Three-user usability comparison, preparation-time savings and satisfaction scores.
- Load behavior, distributed rate limiting, physical-device accessibility and full WCAG audit.
- Public deployment and durable hosting restart/redeploy verification.

## Reproduce

```sh
cd backend
.venv/bin/pytest -q
cd ../frontend
npm run typecheck
npm run build
```

For the isolated preview used during review, the API runs on port 8001 and the frontend on port 3001 with `BACKEND_URL=http://127.0.0.1:8001` and `NEXT_DIST_DIR=.next-preview`.
