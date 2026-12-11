# AI timeout correction — 11 December 2026

The reported failure was reproduced on the public application: HTTP 201 with a
rules fallback after 26.72 seconds and `Adaption unreachable (ReadTimeout)`.
A direct GLM 5.3 Flash call also timed out after 56.57 seconds with a 55-second
read timeout. The model-list endpoint was available and authentication succeeded.

Two alternative models were tested with the same extraction instructions and
JSON schema: Gemma 4 26B A4B IT returned six items in 2.98 seconds; Qwen 3.8 27B
returned seven in 15.58 seconds. Gemma was selected for this workload based on
these observations. The provider remains Adaption, using the existing API key.

Five further requests (minimal website, clothing shop, museum desktop tool,
learning platform, and conflicting budgets) all completed through the hybrid
pipeline in 2.60–5.12 seconds. Every retained quotation matched the source exactly.
Evidence and semantic gates remain enabled. These tests establish observed
availability and quote validity, not complete extraction accuracy or guaranteed
future uptime. Existing gate limitations, such as some reworded deadlines, remain.

The live correction only changes `ADAPTION_MODEL`; the timeout remains bounded
at 25 seconds. There is no automatic billable retry or extra model call on a
failure. Historical analyses retain their recorded model until re-analysis.
Defaults, the local environment, and deployment instructions use the same model.

After the live configuration redeployment, three public-website analyses
(minimal website, clothing shop, learning platform) returned `ai_status: ok`
in 2.18, 3.58, and 2.32 seconds. All 164 backend regression tests passed.
The local backend was restarted and also reports the new model.

Detailed test results: `docs/final-audit/ai-reliability-fix.json`.
