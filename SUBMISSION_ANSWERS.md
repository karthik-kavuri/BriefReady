# BriefReady · Round 3 submission answers

## 1. Final working project link

https://briefready-workspace.vercel.app/

The final production recheck on 19 December 2026 observed frontend and API revision `f3b6fee`. An earlier three-session hosted workflow ran against Vercel `617228f` and Railway `7497ea8`. On either hosted login page, choose **Use demo account** to open a private copy of the same Northstar Bookshop project shown in the PDF. The README provides manual credentials and the judging walkthrough.

## 2. Final source-code repository

https://github.com/karthik-kavuri/BriefReady

The public `main` branch includes the Round 3 application. The production application is [revision f3b6fee](https://github.com/karthik-kavuri/BriefReady/tree/f3b6feee2c45cc6dfa5cae92eb7b00d67d302069).

## 3. Final product PDF

Attach [BriefReady_Round3_Final_Submission.pdf](output/round3-final/BriefReady_Round3_Final_Submission.pdf) for Team Nexus, Kavuri Karthik, IIITDM Kancheepuram. It includes the rubric map, the three original commitments, the Northstar workflow, five architecture diagrams, testing, limitations and roadmap. The [original 48-page walkthrough](output/round3-final/BriefReady_Round3_Final_Product.pdf) remains available.

## 4. Finished features

- Per-revision brief sharing and removal, an explicit retry action after failed project loads, automatic refresh after reconnect and protection against stale responses.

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

Next.js 15, React 19 and TypeScript render both workspaces. A same-origin proxy connects the UI to FastAPI, Pydantic and SQLAlchemy; SQLite records account, evidence, project and revision state and uses Alembic migrations. Background jobs run specialist stages in a single orchestrator. Adaption GLM-5.3 Flash is the source default and was the recorded model in the real-provider evaluation. The provider interface also supports Gemini. Model results go through schema, source/evidence, policy and revision checks before the backend writes facts. Integer-money pricing, budget optimization, authorization and transition guards are deterministic. Clients fetch permission-filtered views after live events.

## 6. Improvements after Round 2

1. **AI-Powered Project Planner and Progress Tracker** turns accepted scope into editable phases, tasks, subtasks, checklists and delivery criteria. It revises the plan after accepted evidence, preserves manual work and exposes permission-filtered delivery progress.
2. **Secure User Authentication and Persistent Cloud Workspace** provides role-specific accounts, persistent sessions and private account-owned projects. Railway stores SQLite on a persistent volume. Refresh and re-login were verified, and the deployment record documents a fixture retained across an earlier redeploy.
3. **AI-Assisted Client Collaboration Portal** uses individual memberships for shared questions, contextual suggestions, independently submitted decisions, group chat, activity, exact-revision approval and author-owned reversal.

## 7. Testing

The current checkout passed **385 backend tests**, production build, standalone TypeScript and lint. The dependency deprecations and clean ESLint result are documented in the [testing report](TESTING_REPORT.md). Separate hosted verification exercised three independent roles, actual inference, PDF export, approvals, progress, chat and reversal. The enhanced recheck verified the deployed demo’s access as both roles, persistence after re-login and route isolation. The fresh isolated Northstar run used real GLM-5.3 Flash, settled in 65.67 seconds with zero recorded stage fallbacks, and left online payments unpriced. The [earlier suggestion evaluation](output/suggestion-verification/report.md) used real Adaption inference for six endpoint checks and three additional state checks.

## 8. Changes from the original proposal

Dedicated role-specific sign-in replaced guest workspace access to support durable ownership, cross-device project continuity and server-side role checks. The proposed shareable link became a client account plus member-specific project credentials so the owner can assign and revoke access without making the project public. Adaption replaced Gemini as the verified primary provider during earlier rounds; a Gemini integration remains available. Dependency visualization and saved scenario comparison remain roadmap work.

## 9. Known limitations and unfinished features

Provider timeouts, rate limits and evidence-validation rejections can delay recommendations. Estimates are editable planning figures. Account recovery, email verification, broad provider-accuracy measurement, accessibility studies, disaster recovery and load testing are unfinished. One earlier hosted document refresh recovered when retried. Sustained live-stream reconnect remains unverified.

## 10. Roadmap

- **Near term:** test long-live reconnect and backup restoration, reduce AI latency, improve retry guidance and broaden device/accessibility checks.
- **Medium term:** add account recovery and email verification, reusable templates, document imports, integrations and project analytics.
- **Long term:** add organization workspaces, stronger access controls, saved scope/budget comparisons and scalable infrastructure.

## 11. Privacy, security, accessibility and responsible design

The API verifies the account role, project membership and action permissions. Passwords are salted and hashed. Session cookies are HTTP-only. AI features send relevant project context to the configured external provider. Client suggestions receive permission-filtered context. A suggestion is an editable draft. The server verifies evidence, protects approved revisions and calculates estimates. Only use synthetic data in the demo. Labelled fields, focus indicators, reduced-motion rules and text feedback support accessible interaction. A 390-pixel browser check passed. A full accessibility audit remains open.

## 12. Participant and contribution record

| Field | Submission value |
| --- | --- |
| Event | TryHackingMe Hackathon by We Code Coders, Round 3 |
| Project | BriefReady |
| Team and size | Team Nexus, 1 participant |
| Leader and sole member | Kavuri Karthik |
| Institution | IIITDM Kancheepuram |
| Contribution | Defined the product, provided design and workflow requirements, tested the interface, reported defects and directed revisions. Responsible for review and submission. |
| Assistance | Antigravity, Codex and ChatGPT assisted development, debugging, testing, deployment and documentation. Adaption provides runtime inference. See [attribution](docs/ATTRIBUTION.md). |
