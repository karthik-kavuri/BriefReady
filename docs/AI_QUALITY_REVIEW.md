# Historical AI review

This file records an earlier GLM 5.2 pass and is not the current release configuration. Current provider: Adaption GLM 5.3 Flash; current measurements and test counts: [Evaluation](EVALUATION.md).

# BriefReady AI reliability review — 11 December 2026

## Current result

That earlier pass used GLM 5.2 through Adaption with low reasoning effort, an 8,192-token output allowance and a 75-second provider timeout. The previous DeepSeek setup completed 7 of 10 examples with AI; GLM completed all 10 without truncation. The ten-case GLM run took 12.34–29.07 seconds per request (median 20.54 seconds). Two later targeted calls also succeeded; one took approximately 60 seconds. These are sample measurements, not a latency guarantee.

## Problems resolved

- Conflicting budget amounts and delivery dates stay unclear. No arbitrary budget ceiling or delivery date is selected, and clarification questions identify the conflict. Reanalysis clears an outdated client-derived budget when it becomes ambiguous.
- Explicit analyser-control directives are masked before both rule extraction and AI requests. The original request remains intact, and source offsets remain valid. The tested embedded Stripe instruction no longer becomes project scope.
- Canonical aliases merge duplicated findings such as patient booking/booking system, portfolio variants, catalog browsing and shopping basket. Distinct operations and independent features sharing one quotation remain separate.
- A rule-backed vague, conditional or approximate fact cannot be promoted to confirmed merely because the model assigns that label.
- Sentence-ending punctuation in quotes no longer causes a condition in the next sentence to change the current sentence's classification.
- A supported AI fact removes its missing-decision placeholder. Website payments are scope, not a selected gateway; a gateway question is generated when none is named.
- Negated or tentative named gateways are not selected providers. Approximate wording in a different sentence no longer makes an exact budget ambiguous.
- Provider failures remain visible after refreshing the request page. The application identifies rules-only results and warns that unusual or reworded requirements may be missed.
- Adaption responses are not stored through the provider API and failed billable requests are not automatically retried.

## Verification

All 137 automated backend tests passed, including extraction, evidence, provider errors, immutable snapshots, scope/answer workflows, budget optimization and the new regressions. The production frontend build passed its TypeScript checks.

The live examples cover a clinic, restaurant, photographer portfolio, course portal, vague requirements, conflicting budgets/dates, reworded online store, offline warehouse app, accessibility portal and an embedded instruction. All ten GLM calls succeeded and all returned evidence quotes matched the original source. Follow-up live tests verified the final vague-wording and payment/gateway guards.

Original user projects were preserved. A separate browser verification example was created to inspect the repaired behavior through the normal frontend.

## Evidence and limits

The [baseline audit](ai-evaluation/2026-12-11.json) records the earlier failures. The [GLM run and follow-up checks](ai-evaluation/2026-12-11-fixed.json) record the improvements. Some follow-up guards were added after the initial GLM run exposed model classification errors; those are covered by targeted live retests and deterministic regression tests. These checks establish the reported fixes on the evaluated inputs; they do not establish universal language-model accuracy or availability.

The final browser check used [a separate verification project](http://localhost:3000/projects/4c4416ac9929432bac73038a8a5384b5?tab=request). It preserves the original embedded instruction for inspection, but that instruction is excluded from the analysis input.
