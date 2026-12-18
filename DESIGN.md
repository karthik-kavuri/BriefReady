# BriefReady interface design

The freelancer workspace uses a dark navigation rail and dense, white data surfaces. The client workspace uses a dark header and a lighter project directory with customer-facing labels. Both use the same status terminology, focus treatment, and deterministic progress.

- Use navy for the workspace identity, slate for secondary text, and restrained blue for links and selected controls. Reserve red for access removal, invalid input, and blocking errors.
- Lead with the project and the next available action. Use metadata on the same row as the item it describes. Keep internal identifiers in revision and evidence views.
- Keep the eight freelancer project sections stable. Use visible tabs for related group views and dedicated pages for task editing, permission changes, and reviews.
- Use a separate browser tab for credential workflows and explicit reversal reviews. Display individual credentials in the current page only when generated or retrieved. Conceal passwords by default.
- Display implementation tasks by phase. Keep status, priority, and linked evidence easy to scan. Use a separate editor for lengthy fields, dependencies, and acceptance criteria.
- Compute overall, phase, and deliverable completion from the same checklist leaves. Show delivery acceptance as a separate milestone.
- On narrow screens, preserve the primary action and use wrapping lists or locally scrolling tables. Do not make the entire page scroll sideways. Keep focus states visible and reduce animation according to system preference.

The planner groups work into a dense, visually stable hierarchy inspired by [Linear](https://linear.app/docs) and uses task dependency terminology consistent with [Asana](https://help.asana.com/s/article/task-dependencies). Credential controls follow the visible owner controls and explicit credential lifecycle shown in [Stripe](https://support.stripe.com/questions/locate-api-keys) and [Render](https://render.com/docs/api-keys).
