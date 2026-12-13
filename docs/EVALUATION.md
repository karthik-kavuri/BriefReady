# Verification results

## Agentic engine update - 13 December 2026

The development branch `feat/agentic-orchestration` refactors the AI features
behind one orchestrator and a versioned prompt registry while keeping the Round 2
UI and deterministic state rules. Current results:

- **235 backend tests passed**, zero failures; TypeScript, ESLint and the
  optimized Next.js build pass.
- Request-intake gate verified live: greetings and topic-only text return 422
  before a brief exists, editing to invalid text preserves the previous brief,
  and a genuinely unusual request that the deterministic gate could not judge
  was accepted by the model gate.
- Identical normalized user-visible output on four mocked end-to-end cases
  against preserved baseline `d5a788b`.
- **8 model calls versus 10** on those cases (-20%): one fewer analysis call and
  one fewer reply call.
- Mocked suite median latency **70.3 ms versus 63.8 ms** (+6.5 ms, local
  orchestration overhead; no network wait). Live provider latency was not
  measurable without an API key.

Full feature trace, schemas, destinations, limitations and reproduction commands:
[Agentic engine verification](AGENTIC_ENGINE.md).

## Round 2 audit - 11 December 2026

Final independent audit baseline f13d6e3; product audit release 0ab5043, followed by
small scope-label/checklist corrections documented in the final release record.
Detailed gates and limitations: [Final audit](FINAL_AUDIT.md).

## Automated checks

- **164 backend tests passed**, zero failures, two test-client dependency deprecation warnings.
- Baseline independently reproduced: **143 passing tests**. **21 added tests** cover the newly found failures.
- **1,000/1,000** seeded random independent-feature knapsack cases matched exhaustive
  brute force, including zero-price options. Seed 20261211; 0–9 optional items.
- Thirty developer-authored focal classification labels pass: **30/30**. These are
  not independently annotated complete requests and do not establish full F1.
- TypeScript, ESLint and optimized Next.js build pass. `next lint` itself emits a
  framework deprecation notice; there are no lint violations.
- Dependency audits after updates: npm **0 known vulnerabilities**; pip-audit
  **0 known vulnerabilities** in the resolved requirements. Snapshot results, not
  a future security guarantee.
- Common credential-pattern scan over nine baseline reachable commits: no matching
  files. This is a limited pattern scan, not proof that every possible secret format
  is absent. Only .env.example is tracked; live .env remains ignored.

## Genuine Adaption measurements

Provider endpoint: `https://api.prod.adaptionlabs.ai/api/v1/chat/completions`.
GLM 5.2 failed two fresh local calls at 26.06/26.31 seconds with a 25-second read
limit and a production call after **75.80 seconds** under the old live timeout.
An authenticated model listing succeeded. A GLM 5.3 Flash availability probe and
then two five-case extraction passes succeeded. The **final recorded five calls**:

| Case | Seconds | Provider result |
| --- | ---: | --- |
| Minimal website | 3.711 | Hybrid, successful |
| Internal ML tool | 5.333 | Hybrid, successful |
| Complex clothing site | 8.183 | Hybrid, successful |
| Prompt injection only | 1.453 | Successful empty extraction; no imagined requirements |
| Learning platform synonyms | 6.126 | Hybrid, successful |

Median **5.333 s**, worst **8.183 s**, success **5/5**. The sub-15-second median
target is met in this small local sample, not established for arbitrary traffic.
The final deterministic gates were also replayed against the saved genuine raw
provider output without further billing: **27/27 exact source quotations valid**.
Agent inspection found **0 unsupported confirmed claims among 16 confirmed
findings in these five requests**. Duplicate descriptions of the ML objective
are supported, but may still require user consolidation. This is agent review,
not independent human validation. Raw inputs, provider items and results:
[recorded evaluation](final-audit/live-adaption.json).

Full requirement precision, recall, F1 and full classification accuracy remain
**unverified**: no complete independently annotated ground truth was available.
Do not interpret exact quote validity or focal-label accuracy as semantic F1.
Available account credits and account-specific rate limits remain unverified.
No automatic billable retry is made after a timeout, rate limit or provider error.
MockTransport tests separately simulate timeout, 401, 402, 429, 500 and malformed JSON.

## Browser evidence

Actual computer interaction tested the no-login homepage, editable sample input,
minimal and complex request analysis, source evidence, immediate brief, copying,
rich-text edit/save, PDF download, checklist completion, approval, replies,
independent Yes/No/Later decisions, conflict resolution, history search/expansion,
price editing, recommendation/application, command search and version comparison.

A fresh workspace on the production deployment domain completed the clothing
scenario with GLM 5.3 Flash and all three supplied replies. Photos and descriptions
remain distinct; payments stay excluded; the admin remains conditional; budget
changes require a decision; later Google login creates an independent deferral
modification; the explicit page list answers the pages question. The older approved
version still displayed INR 40,000 and no later pages while the working draft showed
INR 35,000 and the new pages. No genuine client approval was claimed.

All eight views (home, project list and six project sections) were checked at actual
CSS widths **320, 390, 820, 1024 and 1440**: **40/40** had no document horizontal
overflow. Browser zoom required calibrated viewport overrides; actual innerWidth
was recorded. A transient ERR_NETWORK_CHANGED interrupted one check; a fresh tab
resumed the remaining four. See [measurements](final-audit/responsive.json).
Screenshots in `screenshots/final-audit/` are genuine local/production captures.

Final browser checks on the canonical public URL also analyzed the internal ML request (local network confirmed, evaluation metric unclear) and injection-only input (zero invented confirmed requirements), then verified a fixture rename after reload.

Production HTTP verification confirmed public 200 responses, frontend/backend
release revisions, a retained pre-redeploy project (200), and a stranger denied
that same project (404). A new anonymous browser workspace required no sign-in.
Production log review found startup INFO lines and pip's root-user warning marked
as error-level by the platform; no application traceback was observed in that sample.

## Reproduce

```sh
backend/.venv/bin/python -m pytest -q backend/tests
backend/.venv/bin/python scripts/verify_optimizer.py
cd frontend
npm ci
npm run typecheck
npm run lint
npm run build
npm audit
```

Run `pip-audit -r backend/requirements.txt` from a separate audit environment.
Live model tests consume credits and depend on provider availability; automated
pytest runs use mocked/disabled credentials and do not bill Adaption.
