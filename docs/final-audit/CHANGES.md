# Independent changes and attribution

Baseline f13d6e3 was clean except existing untracked frontend/.gitignore and output/.
Antigravity commit 8410587 added clause boundaries, initial lexical semantic gating,
zero-budget free-option handling, a 25-second default timeout, tests and documentation.
Its 143 tests were independently reproduced. The configured live timeout remained
75 seconds and Railway was pinned to da74e12, so those backend fixes were not live.

This Codex pass found and fixed:

- One shared generic word or a broadly related concept could validate an invented feature.
- Whole-sentence AI quotations could hide negation inside the quote.
- Tentative budgets, dates and page counts could become binding facts.
- Acceptance-criteria offsets could include leading whitespace incorrectly.
- Non-website fallback could lose the explicit project objective and local-network constraint.
- Partial content readiness was reduced to a blanket ownership label.
- Conditional scope, payment and content questions incorrectly reused design wording.
- Distinct conditional features were collapsed into one clarification question.
- An unrelated new feature could answer a conditional-feature question.
- A resolved design answer could immediately generate another design question.
- Reply extraction could ask for an already confirmed budget again.
- Editing an answered question retained stale answer text/source metadata.
- Approving a previously tentative feature could leave it tentative and omit reply offsets.
- Deferring an agreed feature was not represented as an independent modification proposal.
- Explicit page lists were not resolving the pages question in fallback.
- Large and fractional budgets could be rounded/abbreviated before conflict application.
- Conflict decisions did not synchronize the corresponding question answer.
- Long dependency chains could leave unsatisfied prerequisites after the guard limit.
- Model waits held a SQLite write lock unnecessarily.
- Homepage had no editable sample action; loading stages advanced on an arbitrary timer.
- Reanalysis notifications counted superseded findings.
- Several editing fields lacked explicit accessible labels.
- Known dependency advisories remained in nested PostCSS and old Python dependencies.

The selected provider remains Adaption. GLM 5.2 timed out locally and in production;
GLM 5.3 Flash completed the final five-request live evaluation. The model change is
based on that observed availability and the recorded evaluation, not a universal
accuracy or performance guarantee. Framework architecture and production DB remain.
