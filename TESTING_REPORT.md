# BriefReady Round 3 testing report

**19 December 2026 · Team Nexus · Round 3 release**

## Release f3b6fee and hosted recheck

| Test surface | Result | Evidence |
| --- | --- | --- |
| Backend regressions | **385 passed** in 59.02 seconds, two dependency deprecation warnings | [Current-checkout pytest log](output/round3-final/enhanced-evidence/backend.log). Fresh isolated SQLite. Includes mocked model outputs and AI-disabled cases. |
| Frontend checks | **Build, TypeScript and lint passed** | [Current-checkout frontend log](output/round3-final/enhanced-evidence/frontend.log). All 16 static pages generated. Next.js warns about its deprecated lint command. ESLint reported zero warnings and errors. |
| Fresh database | **Migrated to `0022_brief_revision_controls`** | [Migration log](output/round3-final/enhanced-evidence/migration.log), using the README command on an empty SQLite file. Earlier fresh setup also verified frontend `npm ci`. |
| Hosted deployment | **Both platforms report `f3b6fee`** | Direct and proxied API health reported production OK. Vercel metadata reported the same revision. |
| Hosted demo | **Both roles passed** | [Fresh Chrome replay](output/round3-final/enhanced-evidence/hosted-recheck.log). Demo entry, signed-out 401, client-to-owner route 403, refresh and re-login continuity, owner cap and estimate, and client cap and Vercel hosting. The prepared demo snapshot required no AI generation. |
| Fresh local real AI | **Northstar settled in 65.67 seconds** | `AI_REQUIRED=true`, isolated SQLite, configured Adaption GLM-5.3 Flash, zero recorded stage fallbacks. A separate read of the saved estimates verified that payments and checkout were unpriced. [Stage receipts](output/round3-final/enhanced-evidence/local-provider.log) |
| Hosted persistence | **Re-login verified; earlier redeploy retained a fixture** | [Deployment record](docs/DEPLOYMENT.md) documents a pre-deploy fixture visible afterwards to its owner and denied to another session. Railway mounts `/data/briefready.db`. The latest rollout restarted the service. Restoring a backup has not been tested. |

The earlier release walkthrough ran against Vercel `617228f` and Railway `7497ea8`. It exercised fresh standard accounts and separately issued project memberships in three independent sessions. It recorded 49 seconds for a single real hosted intake through the first brief, estimate and AI planner, and it verified a downloaded two-page PDF. It observed one brief refresh failure that recovered on retry of the saved job and one long-lived event stream that reached Vercel's timeout. The short chat update passed. Long-session reconnect remains unverified. [Hosted workflow and recovery record](output/round3-final/live-verification/REPORT.md)

The older release automation recorded 377 backend passes before demo changes and 379 after demo coverage. Those are historical snapshots. The release check used the production app at `f3b6fee`. The first clean frontend build exposed two untracked loading components. Both were added before rebuilding from a Git archive. The prior Railway restart still reported the earlier source. After applying the pinned startup configuration and updating the public Vercel alias, the landing page metadata, proxied API and direct Railway health endpoint all reported `f3b6fee`.

### Live planner and export check

Chrome displayed 15% planner progress. An additional export run reached the 30-second navigation timeout before client login. A repeat waiting for DOM content and visible controls completed the role switch and download. Both pages of the downloaded PDF were parsed. Northstar, the INR 10,000 cap and Vercel were present. The private INR 22,000 estimate was absent. The cause of the first timeout was not isolated.

### Reliability changes in this release

- Four simultaneous local Chrome sessions had exposed connection diagnostics iterating over a changing dictionary. The debug tracker now reads a locked snapshot. A ten-thread test verifies 20 queries and zero outstanding connections. The four browser scenarios passed together with no server errors, with the last repeat login spaced to respect the rate limit.
- A controlled disconnect triggered another stream and fresh reads. A draft survived, and suggestion requests prioritized one question before the next three. A simulated failed project load and delayed older response left the current cap intact. [Local browser checks](output/round3-final/enhanced-evidence/recovery.log)
- A draft implied affordability without evidence. A focused prompt and review change kept the comparison to exact and partial matching. In one trial per model, GLM-5.3 Flash took 15.82 seconds before tuning, DeepSeek V4.1 Flash took 25.50 seconds and GLM-5.2 returned HTTP 503 at 88.39 seconds. After tuning, one local GLM-5.3 Flash generation and review took 13.71 seconds with no recorded fallback. These samples cannot rank general model quality.
- On the public client demo, two choices appeared in 7.645 seconds from navigation. Editing one sent no submission and a 390-pixel viewport showed no horizontal overflow. This measures the visible interaction. Model attribution comes from the separate local provider receipts. [Mobile browser capture](output/round3-final/enhanced-evidence/screens/mobile.png)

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

The regression suite includes mocked model contracts and AI-disabled cases. None of those results are counted as real AI. The real Northstar case was verified locally using configured inference and a persisted plan marked as AI-generated. [Stage metadata](output/round3-final/qa/provider-stages.tsv) lists completed model calls and deterministic steps separately, without client text or credentials. [Browser captures](output/round3-final/screenshots) and [Northstar workflow evidence](output/round3-final/feature-guide) show the same synthetic scenario on local builds.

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

Both production login pages offer **Use demo account** and accept the public synthetic credentials documented in the README. Each browser gets its own short-lived copy. Normal signup remains available for a clean independent project. Physical-device testing, formal accessibility testing, broader semantic accuracy, sustained production load and disaster recovery remain open. See the [final submission](output/round3-final/BriefReady_Round3_Final_Submission.pdf) for the judge-facing test matrices.
