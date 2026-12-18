# BriefReady · Round 3 submission answers

## 1. Final working project link

https://briefready-workspace.vercel.app/

The public Round 3 deployment was verified on 19 December 2026. Vercel serves frontend revision `617228f` and Railway serves API revision `7497ea8`. On either hosted login page, choose **Use demo account** to open a private copy of the same Northstar Bookshop project shown in the PDF. The README provides manual credentials and the judging walkthrough.

## 2. Final source-code repository

https://github.com/karthik-kavuri/BriefReady

The public `main` branch includes the Round 3 application and submission materials.

## 3. Final product PDF

Attach [BriefReady_Round3_Final_Product.pdf](output/round3-final/BriefReady_Round3_Final_Product.pdf). It includes the product tour, architecture, comparison, test evidence and roadmap.

## 4. Finished features

- Separate freelancer and client sign-up and sign-in pages.
- Persistent sessions, account settings, password changes and logout.
- Private account-owned freelancer dashboard and projects.
- Source request snapshots and automated request intake validation.
- Confirmed, unclear, missing and excluded requirements with traceable evidence.
- Prioritized clarification questions, answer attribution and answer history.
- Editable AI-suggested client answer drafts grounded in authorized project context.
- Conflict review and individual scope-change proposals.
- Editable feature estimates and approval-gated budget recommendations.
- Deliverables checklists and completion tracking.
- Rich-text brief editing, copying, and PDF export.
- Working brief refresh, approval snapshots, comparison and brief history.
- Auto-generated implementation roadmap, phases, tasks, subtasks and delivery criteria.
- Manual plan editing, task progress, dependency checks and plan revisions.
- Connected-client dashboards, project credentials and per-member permissions.
- Shared brief review, exact-revision approvals and revision requests.
- Permission-filtered client project progress.
- Group chat, message replies, group activity and personal activity.
- Ownership-checked project change reversal with a conflict preview.
- Live permission-filtered workspace synchronization and unread state.

## 5. Technical architecture and implementation

Next.js 15, React 19 and TypeScript render both workspaces. A same-origin proxy connects the UI to FastAPI, Pydantic and SQLAlchemy; SQLite records account, evidence, project and revision state and uses Alembic migrations. Background jobs run specialist stages in a single orchestrator. Adaption GLM-5.3 Flash is the verified configured model; the provider interface also supports Gemini. Model results go through schema, source/evidence, policy and revision checks before the backend writes facts. Integer-money pricing, budget optimization, authorization and transition guards are deterministic. Clients fetch permission-filtered views after live events.

## 6. Improvements after Round 2

The AI-powered planner turns scope into editable phases, tasks, subtasks and delivery criteria, tracks progress and revises the plan after accepted evidence. Dedicated account authentication provides role-aware entry, persistent sessions and private, account-owned projects. The AI-assisted client portal uses individual memberships for multi-client clarification, progress, collaboration and version-specific approval. Round 3 also connects accepted answers to pricing, brief and planner updates and gives authors a protected path to undo eligible changes.

## 7. Testing

377 backend regressions passed; the production build, standalone TypeScript check and lint passed. Local browser trials tested role isolation, permissions, clarification, budget updates, brief/PDF, plan sync, approvals and reversal. Actual configured Adaption generated the Northstar brief and plan; see the testing report for which checks used mocks, real AI, local Chrome or public HTTP checks. The [live release verification](output/round3-final/live-verification/REPORT.md) records the separately verified Vercel and Railway workflow.

## 8. Changes from the original proposal

Dedicated role-specific sign-in replaced guest workspace access to support durable ownership, cross-device project continuity and server-side role checks. The proposed shareable link became a client account plus member-specific project credentials so the owner can assign and revoke access without making the project public. Adaption replaced Gemini as the verified primary provider during earlier rounds; a Gemini integration remains available. Dependency visualization and saved scenario comparison remain roadmap work.

## 9. Known limitations and unfinished features

Provider timeouts, rate limits and evidence-validation rejections can delay recommendations. Estimates are editable planning figures. Account recovery, email verification, broad provider-accuracy measurement, accessibility studies, disaster recovery and load testing are unfinished. The institution named in the source intake is pending confirmation.

## 10. Roadmap

- **Near term:** align public and tested revisions, verify the hosted judging workflow, establish backup and restore drills, and improve retry guidance.
- **Medium term:** add account recovery and email verification, run accessibility and usability sessions, and test operational concurrency and AI quality.
- **Long term:** add an interactive requirement dependency view, acceptance-test traceability and saved scope/budget scenario comparison.
