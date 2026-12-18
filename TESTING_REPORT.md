# BriefReady Round 3 testing report

**19 December 2026 · Team Nexus · Round 3 release**

## Release evidence

| Test surface | Result | Scope |
| --- | --- | --- |
| Backend regression suite | **377 passed** in 74.79 seconds | Automated pytest checks on the final local application. Two dependency deprecation warnings. |
| Frontend production build | **Passed** | Next.js 15.5.29, all 16 static pages generated, dynamic project and client routes built. |
| Standalone TypeScript and ESLint | **Passed** | `tsc --noEmit` and `next lint`. Next.js reports a lint CLI deprecation. |
| Configured AI | **Adaption / GLM-5.3 Flash** | Required-provider local replay, using synthetic content. The fresh Northstar intake, exhibit brief and automatic planner settled in approximately 43 seconds together. |
| Fresh setup | **Passed** | Clean frontend `npm ci` installed 510 packages; a fresh, isolated SQLite file migrated to `0021_project_section_read_state` using the README command. |
| Account and project seed | **Passed** | Both documented logins, project dashboard access and project credential verification on an isolated database using normal authentication APIs. |
| Hosted reachability | **Passed** | Vercel serves the frontend with revision metadata `617228f`. Both API health routes report `7497ea8`. GitHub contains both deployed revisions. |

Local logs are in [output/round3-final/qa](output/round3-final/qa). The [live verification report](output/round3-final/live-verification/REPORT.md) records the production workflow. The synthetic credentials in README are for the isolated local fixture.

## What was exercised

| Area | Direct evidence |
| --- | --- |
| Authentication and isolation | Local Chrome with separate freelancer and client sessions verified signup, duplicate signup rejection, invalid password, logout and login persistence, profile edits, and invalidation of an independent session after a password change. Client role could not list freelancer projects. |
| Input and intent | Automated cases cover blank requests, greetings or non-project requests, unsupported evidence, wrong IDs, exclusion, deferral, date roles, conditional intent, and explicit two-site scope. |
| Evidence to delivery | A real Northstar intake produced an evidence-backed brief, cost lines and an AI plan. Online payments stayed excluded and unpriced. A freelancer-set Vercel hosting answer appeared in the brief. A client answer saved an INR 10,000 cap against an unchanged INR 22,000 estimate. Brief and plan refreshed. |
| Planner | Real automatic generation and an evidence-driven refresh were exercised in Northstar. A documented planner edit moved client progress from 33% to 44%. Automated tests cover protected and historical edits, stale revisions, cancellation, rejected model output and manual tasks. |
| Shared documents | A client downloaded a valid PDF with the project, cap and hosting detail, then approved the exact shared brief. Owner saw the approval. Tests cover immutable approved snapshots, comparison/restoration, PDF workflow state, and stale approval rejection. |
| Multi-client collaboration | Owner, lead client and reviewer used independent browser contexts. Both clients connected to Northstar. The reviewer could read the brief and progress, with questions, task details and estimates absent; cross-connection read returned 404 and approval returned 403. A wrong project password returned 401. |
| Collaboration and reversal | Local Chrome verified project credentials, private-question isolation, chat replies, normal chat read-state settling, and attributed client answers. A later pending budget amendment was reversible by its client author; the old amount and approved snapshot survived. The freelancer could not reverse that answer. |
| Concurrency and duplicates | Automated tests cover client answer write locks and revision checks, duplicate message retry/idempotence, stale publishing/plan revisions, budget proposals, membership revocation and read-cursor no-op events. This was functional concurrency testing without a load or chaos benchmark. |
| Provider failure and retry | Automated tests use controlled responses for connection failures, invalid contracts, retries, fallback/required behavior, and background job state. A real partial rewrite initially dropped confirmed requirements in Northstar. The corrected full-evidence retry completed the existing operation with the same validator. A pending-only budget change now preserves the approved document. |

Several rapid logins during capture hit the authentication rate limit. Later captures used sequential logins with the same isolated accounts. A local Chrome startup/navigation error and initial harness mismatches were retried before capture.

The regression suite includes mocked model contracts and AI-disabled cases. None of those results are counted as real AI. The real Northstar case was verified locally using configured inference and a persisted plan marked as AI-generated. [Stage metadata](output/round3-final/qa/provider-stages.tsv) lists completed model calls and deterministic steps separately, without client text or credentials. [Browser captures](output/round3-final/screenshots) and [earlier verified Northstar budget, brief and reversal evidence](output/two-account-audit) show the same synthetic scenario on local builds.

## Historical real-provider evidence

The 17 December [suggestions report](output/suggestion-verification/report.md) used real Adaption GLM-5.3 Flash on clothing catalogue, admissions, conference and veterinary bookings. Six suggestion endpoints passed, with a 23.26-second median. Three additional budget, approved-scope and reversal state scenarios passed; the reversal peak was 136.16 seconds. Its focused browser tests cover selecting drafts, preserving unsaved text and refreshing stale suggestions. Earlier artifacts record schema and quote failures and transient provider rate limits. These figures describe that earlier revision. They do not establish a current accuracy rate or latency SLA.

The Round 2 evaluation and any old provider comparisons are historical. The 50-case external baseline was unavailable for exact replay. No precision/recall target, independent usability study, formal penetration test, disaster recovery or production-scale load test is claimed.

## Replay

Use the [README](README.md) to start the API and frontend. For AI checks, ensure a valid provider is configured and `AI_REQUIRED=true`. Keep account sessions in separate browser profiles.

1. Create a freelancer account. Start **Northstar Bookshop** with the request below. Wait for analysis and plan generation.
2. Open Clarifications and confirm Vercel hosting. Open **Client Collaboration**, create a group, and add two members. Give Jamie question, brief, progress, chat, and approval permissions. Give Morgan only brief and progress.
3. Create two client accounts and connect each using its own valid credentials. Share a budget question and the brief where enabled. Confirm the restricted client cannot submit answers or approve.
4. Submit a cap as Jamie. Keep any quoted estimate distinct from the budget. Check the revised working brief and implementation plan, the price gap, and the client’s view. Download and approve the exact revision.
5. Propose a different cap, confirm it stays pending, then preview and reverse your own unapproved amendment. Verify the current approval and the committed cap remain in place.

> Build a book catalogue website for Northstar Bookshop. Visitors can browse books and search by title. We will supply cover photos and book titles. Do not include online payments. We have not set a project budget.

Example clarification: “I can approve up to INR 10,000. Please check with me before exceeding that cap.”

## Northstar login demo follow-up

- The complete backend suite passed **379 tests** after adding demo isolation and expiry coverage. The frontend production build, standalone TypeScript and lint checks passed.
- Production-build browser checks opened both login buttons, used the public credentials manually, switched roles in the same browser, verified separate copies across browser profiles, and downloaded the preapproved Northstar brief.
- The demo reuses the production verification scenario with an open title-search practice question. [Demo login and client screenshots](output/round3-final/demo).

## Remaining release checks

The public Round 3 application is available with normal signup. The documented judge credentials are for the local fixture. Confirm affiliation before submission, as the source document labels it unverified. Physical device, accessibility, broad semantic accuracy and production operational validation remain open.
