# BriefReady Round 3 live verification

**19 December 2026 · Production · Synthetic Northstar Bookshop project**

- [Public Vercel site](https://briefready-workspace.vercel.app/) serves frontend revision `617228f`. The [Railway API](https://briefready-api-production.up.railway.app/api/health) and the site’s proxied health route report `7497ea8`. The frontend follow-up changed only routing for the client connection form. Both revisions are in [GitHub main](https://github.com/karthik-kavuri/BriefReady).
- Railway reported the release deployment successful and logs show the final migration through `0021_project_section_read_state`. The production service kept its existing volume and provider configuration. A new stable server-side key enabled member credentials.
- Chrome used three independent sessions for the freelancer, the lead client and a restricted reviewer. All account and project data used for verification was synthetic.

| Workflow | Production result |
| --- | --- |
| Freelancer account and project | Signup, authenticated dashboard and project creation passed. A signed-out request got HTTP 401 and a client calling the freelancer project list got HTTP 403. |
| Real AI intake and planning | The request produced a brief, estimate and AI-mode implementation plan. They settled together in 49 seconds. Explicitly excluded online payments remained unpriced. |
| Client accounts and access | Both clients connected through the UI with separately issued credentials. The reviewer could see the brief and overall progress, with questions, task detail and private estimates withheld. A cross-client connection read was denied with HTTP 404 and an unauthorized approval with HTTP 403. |
| Client suggestions and answers | A live AI suggestion populated the editable answer field while the question stayed open. The lead client submitted a separate explicit budget answer. |
| Source-to-document sync | Vercel hosting and the INR 10,000 cap appeared in the revised brief. The INR 22,000 estimate remained intact, with an INR 12,000 gap. The implementation plan refreshed. |
| PDF and version approval | The client downloaded a two-page PDF. Extracted text contained Northstar, the INR 10,000 cap and Vercel hosting. The lead client approved the exact shared revision; both workspaces showed the approval. |
| Undo and persistence | A proposed INR 9,000 amendment stayed pending with the approved document and INR 10,000 cap intact. The client could undo the proposal. The freelancer was denied access to that client-owned reversal. |
| Planner and progress | Completing a task advanced progress from 0% to 15% in both client projections. The reviewer retained only high-level progress permissions. |
| Chat and sessions | The client received a newly posted chat message through authenticated live synchronization. Logout denied project access; login restored the saved connection. The final chat/session browser pass recorded zero uncaught page errors. |

## Issues observed and recovery

- The connection form was briefly treated as a project slug, causing a background notification request to return HTTP 404. The frontend follow-up excludes the form from project routes. The staged and public deployments both passed a browser check that verified zero bogus calls and HTTP 200 on a real project notification request.
- The first hosted AI brief refresh failed while the budget answer stayed saved. Retrying the existing saved job synchronized the document without re-entering the answer, changing the estimate, or weakening evidence checks.
- Transient browser/API transport failures required resuming the same synthetic project. The approval POST succeeded, and a fresh browser read confirmed the approval in both workspaces.

The [screenshots](./) and [downloaded brief](Northstar_Live_QA_Brief.pdf) accompany this walkthrough. This was a representative functional release check. Broader browser and device coverage, provider-error frequency and production load remain open. The local judge credentials in the README apply to the isolated setup. The hosted workspaces use normal signup.
