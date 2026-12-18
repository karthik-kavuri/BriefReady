# API contract

FastAPI publishes the current schema at `/api/openapi.json` and interactive docs at
`/api/docs`. The same-origin proxy uses the anonymous HttpOnly session cookie.
Valid foreign resource operations return 404. Input failures return 422; stale
optimizer recommendations and duplicate scope decisions return 409. Requests that
are greetings, unrelated text or topics with no analysable work return 422 before
a brief is created or replaced. Provider failures return usable rule results with
a generic review warning; no AI, agent or job activity is exposed in API payloads.

| Resource | Operations |
| --- | --- |
| `/api/health` | GET status, environment and release revision |
| `/api/projects` | GET with optional q search; POST optional name/client and request_text <= 8,000 chars |
| `/api/projects/sample` | POST server sample through genuine analysis |
| `/api/projects/{id}` | GET workspace, PATCH metadata, DELETE own project |
| `/api/projects/{id}/request` | POST replace/analyze request as a new snapshot; DELETE clears visible request while preserving source history |
| `/api/projects/{id}/reanalyze` | POST reanalysis |
| `/api/requirements/{id}` | PATCH manual finding; DELETE |
| `/api/projects/{id}/responses` | POST subsequent client message; returns answers, conflicts, scope proposals, questions and workspace |
| `/api/responses/{id}` | DELETE own response |
| `/api/projects/{id}/questions` | POST manual question |
| `/api/questions/{id}` | PATCH text/priority/dismissal/manual answer; DELETE |
| `/api/conflicts/{id}/resolve` | POST keep_previous / accept_new / later |
| `/api/scope-changes/{id}/decision` | POST yes / no / later independently |
| `/api/projects/{id}/budget` | PUT confirmed budget_inr or null |
| `/api/projects/{id}/pricing` | POST estimate |
| `/api/pricing/{id}` | PATCH price/name/essential/priority/included; DELETE |
| `/api/projects/{id}/optimize` | POST independent-feature knapsack recommendation |
| `/api/projects/{id}/optimize/apply` | POST revision to apply recommendation atomically |
| `/api/projects/{id}/brief` | PATCH sections/edited_fields |
| `/api/projects/{id}/brief/refresh` | POST explicit regeneration |
| `/api/projects/{id}/brief/approve` | POST note to record approval snapshot |
| `/api/projects/{id}/versions/{version}` | GET saved snapshot |
| `/api/projects/{id}/versions/{version}/compare` | GET diff against draft or selected version |
| `/api/projects/{id}/versions/{version}/restore` | POST restore into working draft |
| `/api/projects/{id}/plan/history` | GET independent plan revisions |
| `/api/projects/{id}/plan/history/{revision}/use` | POST restore a plan as a new plan revision |
| `/api/projects/{id}/history` | GET aggregate project audit; restore individual items from their section histories |
| `/api/projects/{id}/deliverables` | POST proposed checklist entry |
| `/api/deliverables/{id}` | PATCH text/done; DELETE |

Money storage is integer paise. Public input amounts are INR; estimates are editable,
not market-verified quotes. The provider endpoint is
`https://api.prod.adaptionlabs.ai/api/v1/chat/completions`. It is called only by the backend.
