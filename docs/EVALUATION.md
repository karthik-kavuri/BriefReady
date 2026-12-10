# Evaluation and test results

Last run: **10 December 2026**, local development machine (macOS, Python 3.13).
Everything below was measured during the build. Nothing is projected or invented.

## Automated test suite

```bash
cd backend && source .venv/bin/activate && pytest -q
# 69 passed
```

| File | Tests | What it protects |
| --- | ---: | --- |
| `tests/test_api_flow.py` | 6 | Full official scenario, conflicts, scope decisions, optimisation, approved versions, removal closing its question, session isolation, validation, sample project. |
| `tests/test_evidence.py` | 9 | Exact offsets, fabricated quotes, whitespace tolerance, negation (including bare "No …"), conditionals, quantity phrases. |
| `tests/test_rules.py` | 9 | Generalisation beyond the sample, feature gating, negation/conditional features, owner resolution, vague wording, approximate budgets, deadline anchoring, one-question-per-field. |
| `tests/test_knapsack.py` | 13 | Feasibility, essential reservation, value maximisation, tie-breaks, empty/over-budget cases, order independence. |
| `tests/test_generalization.py` | 32 | 12 unseen requests across 12 domains + 7 budget formats + owner wording. |

Frontend checks (same date):

```bash
cd frontend && npx tsc --noEmit   # clean
npm run build                     # 5 routes, production build succeeds
```

## Evidence invariants on unseen requests

Measured by running the deterministic extractor over the 12 requests in
`tests/test_generalization.py`:

| Metric | Result |
| --- | ---: |
| Requests | 12 |
| Evidence-bearing claims (confirmed + unclear + excluded) | 28 |
| Claims whose quote is an exact substring with correct offsets | **28 / 28 (100%)** |
| Fabricated or missing quotes on a claim | 0 |
| Missing decisions derived (no quote by design) | 76 |
| Explicit exclusions correctly excluded | 1 / 1 ("No online payments") |
| Median deterministic extraction time | **0.1 ms** |
| Maximum deterministic extraction time | 1.5 ms |

The 12 requests cover: salon booking, portfolio/blog, restaurant reservations,
fitness app, internal sales dashboard, SaaS landing page, real-estate listings, law
firm site, jewellery store, music-festival site, NGO donations, fitness coaching.
They were written for the test, not copied from the sample.

**What these numbers mean:** the rules engine never needs to invent evidence, and the
same invariant is enforced on Gemini output. They do **not** mean extraction recall is
100% — the rules engine is intentionally conservative and misses some implicit
features. That is what the optional AI accelerator is for; its output is subject to
the same checks.

## Not measured (honest gaps)

- No human-labelled 30-case F1 benchmark was run. The Round 1 review listed this as a
  target; it remains a Round 3 task.
- No live Gemini run was possible in this environment because `GEMINI_API_KEY` was not
  supplied. The hybrid merge path is exercised by validation tests, but real provider
  latency, retries and model behaviour are unverified.
- No user testing or satisfaction scores were collected. Do not cite any.
- No load test. The API is single-process and the SQLite rate limiter is in-memory.

## Reproduce

```bash
cd backend
source .venv/bin/activate
pytest -q
pytest tests/test_generalization.py -q
```

The evaluation script used for the table above is reproducible from the same test
inputs; it asserts the quote invariant rather than only reporting it.
