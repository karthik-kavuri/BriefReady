# Final independent product audit

11 December 2026 · Team Nexus · Kavuri Karthik · Solo project

**READY for Round 2 demonstration and submission, with the limitations below.**
This is an evidence-based engineering assessment, not a guarantee of qualification
or perfect extraction. The competition form has not been submitted.

## Implementation summary

Baseline: f13d6e3, with Antigravity commit 8410587 independently reviewed. Its
143 tests, conditional clause boundaries and zero-budget free-option fix reproduced.
Production was still running da74e12, and its 75-second timeout had not adopted the
new default. Existing untracked frontend/.gitignore and output/ were preserved.

[Detailed problems and fixes](final-audit/CHANGES.md) records the newly corrected
semantic guard, negation, tentative facts, non-website fallback, content readiness,
question lifecycle, conditional scope promotion, explicit page lists, deferrals,
precise budget conflicts, long dependency chains, loading and dependency issues.
A final browser pass also corrected the modification badge and kept every
conditional feature visible in outstanding decisions; accepted proposals now resolve
their corresponding scope question. Docker Compose now configures Adaption.

Main changed files: backend/app/services/{evidence,extraction,rules,questions,
workspace,knapsack}.py; backend/app/routers/clarify.py; config.py, main.py, schemas.py,
requirements.txt; frontend/app/{page,layout}.tsx; components/paste-box.tsx;
components/tabs/{request,clarification,costs,brief}.tsx; package.json/lockfile;
docker-compose.yml; regression tests, optimizer script and documentation.

No frontend/backend rebuild, login, database reset or unrelated feature expansion
was introduced. Production uses Adaption GLM 5.3 Flash after GLM 5.2 timeouts.

## Testing summary

- Backend: **164 total, 164 passed, 0 failed; 21 added tests** versus the 143 baseline.
- Two test-client dependency deprecation warnings remain; no application failures.
- Optimizer: **1,000/1,000** seeded comparisons against exhaustive independent-feature optima.
- Authored focal labels: **30/30**; not full precision/recall/F1.
- Final five live Adaption cases: **5/5 successful**, median **5.333 s**, worst **8.183 s**.
- Recorded final-gate quotations: **27/27 valid**. Agent review found **0 unsupported
  confirmed claims among 16 confirmed findings** in those five synthetic requests.
- Full precision, recall, F1, full classification accuracy and independent-human
  unsupported-claim rate remain **unverified**. Do not turn small-sample evidence into
  a universal guarantee. Credits and account-specific provider limits unverified.
- Types, lint and production build pass; current dependency audits report zero known
  npm and Python requirement vulnerabilities. Framework lint deprecation is disclosed.
- Forty browser page/viewport cases at actual widths 320/390/820/1024/1440: no document overflow.
- Local/provider-failure checks and production browser workflow both exercised real UI.
  Production browser used a fresh anonymous deployment-host workspace, genuine AI,
  all three client replies, independent changes, conflict resolution and immutable
  approved-version comparison. The saved INR 40,000 version remained unchanged
  while the working draft held INR 35,000 and the newly confirmed pages.
- Additional UI checks: copy, rich text/save, PDF download, checklist completion,
  history search/expand, editable price, optimizer preview/apply, modal and command
  palette navigation. API tests cover manipulation and foreign ownership of child
  resources. No physical phone or full assistive-technology certification is claimed.

Evidence: [Evaluation](EVALUATION.md), [live AI data](final-audit/live-adaption.json),
[optimizer](final-audit/optimizer.json), [responsive measurements](final-audit/responsive.json),
[production release record](final-audit/production-verification.json),
[genuine screenshots](screenshots/final-audit/).

## Deployment summary

Vercel frontend and Railway backend are live at the existing public URL. Source
release identifiers, deployment identifiers and latest verification are recorded in
[the production release record](final-audit/production-verification.json). The release
marker is exposed in backend health and frontend HTML metadata; it does not expose
credentials. The documentation commit may follow the deployed product commit;
no application code is intentionally left undeployed.

SQLite remains on the same `/data` volume. The pre-deploy probe survived deployment
and returned 404 to a fresh stranger session. Browser refresh and backend restarts
also retained isolated local test records. No production data was reset. Logs sampled
startup INFO output and pip's root-user warning; no application traceback observed.

## Final acceptance gates

“Passed” means checked against the stated evidence, not mathematically guaranteed
for every possible request. Full research targets remain separate limitations.

| Gate | Status | Evidence |
| --- | --- | --- |
| 1 Mandatory workflow | Passed | Local and fresh production browser flows |
| 2 Relevant exact evidence | Passed | Guard regressions; 27/27 live quotes and bounded agent semantic review |
| 3 Conditions and negation | Passed | Regressions and complex clothing request |
| 4 Editable/copyable brief and checklist | Passed | Browser edits, copies, PDF and completion |
| 5 Prioritized questions | Passed | Browser plus lifecycle/priority API coverage |
| 6 Responses/conflicts/scope decisions | Passed | Three production replies, independent decisions and regression coverage |
| 7 Costs and knapsack | Passed | Browser preview/application and 1,000 exhaustive comparisons |
| 8 Immutable approved versions | Passed | Production saved-vs-current comparison and snapshot tests |
| 9 Anonymous isolation | Passed | Project and child endpoint tests; production 404 |
| 10 Backend suite | Passed | 164 passed, zero failed |
| 11 Frontend build | Passed | Optimized build, typecheck and lint |
| 12 Browser end-to-end | Passed | Genuine local and production interaction plus screenshots |
| 13 Public website/no sign-in | Passed | Anonymous browser and public HTTP 200 |
| 14 Public source/submission links | Passed | Repository and frontend public HTTP 200 |
| 15 Current documentation | Passed | README, architecture/API, deployment, evaluation, checklist and report synchronized |
| 16 Updated PDF evidence | Passed | Generated submission PDF, genuine captures and visual page inspection |
| 17 Three Round 3 improvements | Passed | Dependency graph, acceptance/test traceability, multi-scenario simulation |
| 18 Assistance/dependencies disclosed | Passed | Attribution and submission PDF |

## Strict judging assessment

| Official category | Estimated mark | Deduction |
| --- | ---: | --- |
| Core end-to-end workflow | 29/30 | Rules fallback has less domain recall than healthy AI |
| Technical depth and reliability | 22/25 | -2 complete independent semantic/F1 benchmark absent; -1 single-instance limits and untested sustained concurrency/recovery |
| Progress against plan | 19/20 | Formal human usability research remains incomplete |
| Three original improvements | 15/15 | Evidence clarification, version-aware scope and independent knapsack demonstrated |
| Usability | 9/10 | Full WCAG/assistive-device and physical-phone validation pending |
| **Total** | **94/100** | Agent estimate; no judge endorsement or qualification guarantee |

Remaining blockers: none for the demonstrated Round 2 workflow and prepared submission.
Remaining limitations: English/INR-centered rules, conservative lexical entailment,
possible duplicate AI paraphrases, small live sample, anonymous cookie recovery,
per-process rate limiting, SQLite single-writer behavior, startup GitHub/PyPI
availability, no account-credit inspection, no formal human study or complete F1.
General semantic modification parsing remains bounded: explicit future-phase
changes are supported; arbitrary rewrites may need manual clarification.

## Submission materials

[Submission pack](SUBMISSION.md), [feature checklist](FEATURE_CHECKLIST.md),
[architecture](ARCHITECTURE.md), [API](API.md), [Round 2 report](ROUND2_REPORT.md),
[contribution/assistance](ATTRIBUTION.md), and `BriefReady_Round2_Review.pdf`.
