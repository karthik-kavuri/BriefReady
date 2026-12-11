# BriefReady - Round 2 implementation report

Team Nexus · Kavuri Karthik · Solo participant · 11 December 2026
TryHackingMe Hackathon by We Code Coders · Round 2 - The Build

## Product outcome

A new visitor opens the website without login, pastes an arbitrary project request,
analyzes it, reviews confirmed/unclear/missing findings beside original wording,
and immediately obtains an editable brief, deliverables and prioritized client
questions. Budget entry, clarification completion and scope approval are optional
later work. The light Bento Intelligence design and existing useful animations remain.

Implemented functionality includes anonymous persistent projects, exact source
quotations, conservative hybrid extraction, adaptive clarification, subsequent client
responses, conflicts, independent scope decisions, response history, editable
feature estimates, priority-based 0/1 knapsack, rich-text editing, direct PDF export,
checklist delivery status, immutable approved snapshots, comparison and restoration.
[Completed feature checklist](FEATURE_CHECKLIST.md) distinguishes partial and future areas.

## Three original innovations - explanation for judges

1. **Evidence-Locked Adaptive Clarification.** AI proposes findings; typed validation,
   exact source/offset checks and conservative semantic/modifier checks filter them.
   Questions derive from real gaps and keep supporting client evidence. Example:
   payments excluded now and Razorpay considered later do not become payment scope.
2. **Version-Aware Scope Intelligence.** Subsequent replies produce independent
   proposals and old/new fact conflicts. Yes changes only that proposal, No preserves
   scope, and Later leaves it pending. Accepted changes record actual estimate deltas.
   The working brief evolves; an earlier approved snapshot remains immutable.
3. **Intelligent Budget Optimization.** Editable INR estimates reserve essentials
   first. A dynamic program maximizes optional-feature priority under remaining budget
   with deterministic ties. The result needs manual approval and a matching revision.
   Estimate inclusion never silently rewrites client-confirmed requirements.

## Verification and limitations

164 backend tests pass; 1,000 independent optimizer cases match exhaustive solutions;
frontend types/lint/build pass. Five genuine final Adaption extractions succeed,
median 5.333 seconds, worst 8.183 seconds; 27/27 recorded exact quotes validate.
Forty browser view/width checks show no document overflow. Production browsing
verified the central workflow, three client replies, scope decisions, budget conflict,
explicit pages, version comparison and historical budget preservation. A prior-deploy
project remained available and a stranger received 404. Full metrics and evidence:
[Evaluation](EVALUATION.md). These are agent tests, not independent human feedback.

Full precision/recall/F1 and full classification accuracy remain unverified. The
semantic guard is conservative lexical validation, not general entailment. Unusual
wording may need manual correction. Physical-device/assistive-technology testing,
formal usability research, distributed rate limiting, load testing and disaster
recovery remain future validation. Estimates are editable starting points, not
market prices. No developer-time estimator or client-login portal was introduced.

## Changes from the original plan

The original proposal specified Google Gemini for AI-assisted requirement extraction.
During Round 2 development, we migrated to Adaption AI to utilize available API credits
and improve operational cost feasibility while preserving the hybrid requirement-validation
architecture and core product objectives.

The original planned Round 3 optimizer was completed in Round 2. SQLite/persistent
hosting was retained, the frontend evolved into the existing light Bento design,
and direct proposal-style PDF export was added. GLM 5.2 was replaced by GLM 5.3 Flash
within Adaption after reproduced timeouts and the recorded sample evaluation.
The proposed F1 >=90% and formal user-testing outcomes are targets, not achieved claims.
No unchanged proposal feature is relabeled as new future work.

## Three meaningful Round 3 additions

1. Interactive requirement dependency graphs, prerequisite/incompatibility detection
   and downstream impact explanations. Extend the existing post-DP helper into
   user-authored dependency intelligence; do not claim constrained global optimality.
2. Acceptance-criteria and test traceability: proposed measurable criteria linked to
   confirmed requirements, deliverables and verification tests, with suggestions
   kept separate until the client confirms them.
3. Multi-scenario scope/budget simulator: save and compare alternative scopes,
   budgets and dependency-aware selections without changing the current project.

## Research and contribution

Research inherited from the original proposal is third-party evidence, not a
freelancer-specific study by the participant. Franch et al. interviewed 24 practitioners
at 12 Swedish IT companies; 19 mentioned ambiguity/incompleteness/inconsistency.
NaPiRE analyzed data from 228 companies in ten countries. Squarespace Circle's
2026 report found 37% naming scope creep in its 1,034-designer survey. Circle's
sample is not representative of every freelancer. Sources:
[Franch et al.](https://link.springer.com/article/10.1007/s00766-023-00399-7),
[NaPiRE](https://link.springer.com/article/10.1007/s10664-016-9451-7),
[Squarespace Circle](https://pros.squarespace.com/web-design-industry-report).

Karthik supplied product direction, evaluation materials and decisions. Antigravity,
Codex and ChatGPT provided significant development/research/document assistance;
Adaption powers runtime extraction. Exact attribution and dependencies are in
[Attribution](ATTRIBUTION.md). No form was submitted automatically or history backdated.

Live: https://briefready-workspace.vercel.app/
Source: https://github.com/karthik-kavuri/BriefReady
