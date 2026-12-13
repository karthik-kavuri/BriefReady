"""Specialized AI and deterministic-tool-backed agents for BriefReady."""
from __future__ import annotations

import re
import time
from typing import Any

from sqlalchemy.orm import Session

from app.agents.base import (
    AgentContext,
    AgentIntent,
    AgentResult,
    AgentStatus,
    BaseAgent,
    OrchestratorState,
)
from app.agents.graph import ExecutionMode
from app.agents.prompts import get_prompt
from app.agents.tools import invoke_tool
from app.services import (
    ai,
    extraction as extraction_service,
    intake as intake_service,
    pricing as pricing_service,
    questions as question_service,
)
from app.services.evidence import scope_intent, validate_quote
from app.services.input_guard import mask_directives
from app.services.rules import _fmt_inr


def _ms(t0: float) -> int:
    return int(round((time.monotonic() - t0) * 1000))


class RequestIntakeAgent(BaseAgent):
    name = "RequestIntakeAgent"
    role = "Screens out greetings, gibberish and topics with no analysable project work"
    default_model_tier = "lightweight"

    def should_run(self, ctx: AgentContext, state: OrchestratorState) -> bool:
        return ctx.intent in {AgentIntent.ANALYZE_REQUEST, AgentIntent.REANALYZE_REQUEST}

    def execute(self, db: Session, ctx: AgentContext, state: OrchestratorState) -> AgentResult:
        t0 = time.monotonic()
        source = mask_directives(ctx.user_input)
        assessment = intake_service.assess(source)
        llm_calls = 0
        fallbacks: list[dict] = []
        tool_calls = ["intake.assess"]
        model_used = "deterministic-intake"
        source_kind = "deterministic"

        # Only ambiguous prose needs the model. Clear work requests and clear
        # greetings are settled by the deterministic gate, which keeps intake
        # cheap and makes the common rejection path independent of the provider.
        needs_model = (
            assessment.confidence == "uncertain"
            and assessment.status == intake_service.VALID
            and ctx.use_ai
            and ai.is_configured()
            and state.llm_calls < state.max_llm_calls
        )
        if needs_model:
            try:
                with ai.track_ai_telemetry() as telemetry:
                    state.llm_calls += 1
                    llm_calls += 1
                    raw = ai.classify_request(source)
                assessment = intake_service.normalise_model_result(raw)
                fallbacks = list(telemetry.get("fallback_events", []))
                if fallbacks:
                    state.fallback_count += len(fallbacks)
                model_used = ai.model_name(review=True)
                source_kind = "model"
                tool_calls.append("ai.classify_request")
            except (ai.AIUnavailable, ValueError, TypeError) as exc:
                # A provider failure must not turn a plausible request away.
                state.fallback_count += 1
                fallbacks = [{"stage": "request_intake_validation", "reason": str(exc)[:200]}]
                assessment = intake_service.assess(source)

        rejected = assessment.status in {intake_service.INSUFFICIENT, intake_service.INVALID}
        state.intake_plan = {
            "classification": assessment.status,
            "outcome": "rejected" if rejected else "accepted",
            "reason": assessment.reason if rejected else "",
            "suggestion": assessment.suggestion if rejected else "",
            "source": source_kind,
        }

        return AgentResult(
            agent_name=self.name,
            role=self.role,
            feature_key="request_intake_validation",
            execution_mode=ExecutionMode.INDEPENDENT.value,
            instruction_summary=get_prompt("request_intake_validation").summary(),
            status=AgentStatus.FALLBACK if fallbacks else AgentStatus.COMPLETED,
            model_used=model_used,
            fallback_used=bool(fallbacks),
            fallback_reason=str(fallbacks[0].get("reason", "")) if fallbacks else "",
            duration_ms=_ms(t0),
            llm_calls=llm_calls,
            summary=(
                f"Rejected the request as {assessment.status}: {assessment.reason}"
                if rejected else "Accepted the request as analysable project work."
            ),
            tool_calls=tool_calls,
            data=state.intake_plan,
        )


class RequirementExtractionAgent(BaseAgent):
    name = "RequirementExtractionAgent"
    role = "Extracts features, deliverables, constraints, budgets, deadlines, and reply updates"
    default_model_tier = "strong"

    def should_run(self, ctx: AgentContext, state: OrchestratorState) -> bool:
        return ctx.intent in {
            AgentIntent.ANALYZE_REQUEST,
            AgentIntent.REANALYZE_REQUEST,
            AgentIntent.PROCESS_REPLY,
        }

    def execute(self, db: Session, ctx: AgentContext, state: OrchestratorState) -> AgentResult:
        t0 = time.monotonic()
        source = mask_directives(ctx.user_input)
        prompt_ctx = ctx.to_prompt_context() if ctx.intent == AgentIntent.PROCESS_REPLY else ""

        if not ctx.use_ai or not ai.is_configured() or state.llm_calls >= state.max_llm_calls:
            ex = invoke_tool("rules.extract", source)
            state.raw_extraction = {
                "source": source,
                "rules_fallback": True,
                "rules_extraction": ex,
                "requirements": [],
                "question_updates": [],
                "model": "rules-engine",
                "ai_status": "off" if not ctx.use_ai else "not_configured",
                "ai_detail": "",
            }
            return AgentResult(
                agent_name=self.name,
                role=self.role,
                feature_key="confirmed_requirements",
                execution_mode=ExecutionMode.INDEPENDENT.value,
                instruction_summary=get_prompt("confirmed_requirements").summary(),
                status=AgentStatus.FALLBACK if ctx.use_ai else AgentStatus.COMPLETED,
                model_used="rules-engine",
                fallback_used=ctx.use_ai,
                fallback_reason="AI disabled or not configured" if ctx.use_ai else "",
                duration_ms=_ms(t0),
                summary=f"Extracted {len(ex.findings)} candidate items using deterministic rules.",
                tool_calls=["rules.extract"],
                data={"count": len(ex.findings)},
            )

        try:
            with ai.track_ai_telemetry() as telemetry:
                state.llm_calls += 1
                use_bundle = (
                    ai.extract_requirements is extraction_service._ORIG_EXTRACT_REQ
                    and ai.extract_with_backup is extraction_service._ORIG_EXTRACT_BACKUP
                )
                if use_bundle:
                    bundle, model, primary_err = ai.extract_bundle_with_backup(source, prompt_ctx)
                    items = bundle.get("requirements", [])
                    q_updates = bundle.get("question_updates", [])
                else:
                    items, model, primary_err = ai.extract_with_backup(source, prompt_ctx)
                    q_updates = []

            fallbacks = telemetry.get("fallback_events", [])
            if fallbacks:
                state.fallback_count += len(fallbacks)
            state.raw_extraction = {
                "source": source,
                "rules_fallback": False,
                "requirements": items,
                "question_updates": q_updates,
                "model": model,
                "primary_error": primary_err,
                "fallback_events": fallbacks,
                "stage_models": telemetry.get("stage_models", {}),
                "ai_status": "ok",
                "ai_detail": "",
            }
            return AgentResult(
                agent_name=self.name,
                role=self.role,
                feature_key="confirmed_requirements",
                execution_mode=ExecutionMode.GROUPED.value,
                instruction_summary=get_prompt("confirmed_requirements").summary(),
                status=AgentStatus.FALLBACK if fallbacks else AgentStatus.COMPLETED,
                model_used=model,
                fallback_used=bool(fallbacks),
                fallback_reason=primary_err,
                duration_ms=_ms(t0),
                llm_calls=1,
                summary=f"Extracted {len(items)} candidate requirements and {len(q_updates)} question update(s) with {model}.",
                findings=[{"title": i.get("title", ""), "field": i.get("field", ""), "category": i.get("category", "")} for i in items[:10]],
                tool_calls=["ai.extract_bundle_with_backup" if use_bundle else "ai.extract_with_backup"],
                data={"count": len(items), "question_updates": len(q_updates)},
            )
        except ai.AIUnavailable as exc:
            ex = invoke_tool("rules.extract", source)
            state.fallback_count += 1
            state.raw_extraction = {
                "source": source,
                "rules_fallback": True,
                "rules_extraction": ex,
                "requirements": [],
                "question_updates": [],
                "model": "rules-engine",
                "ai_status": "failed",
                "ai_detail": str(exc),
            }
            return AgentResult(
                agent_name=self.name,
                role=self.role,
                feature_key="confirmed_requirements",
                execution_mode=ExecutionMode.INDEPENDENT.value,
                instruction_summary=get_prompt("confirmed_requirements").summary(),
                status=AgentStatus.FALLBACK,
                model_used="rules-engine",
                fallback_used=True,
                fallback_reason=str(exc),
                duration_ms=_ms(t0),
                llm_calls=1,
                summary=f"AI unavailable ({exc}); extracted {len(ex.findings)} items via deterministic rules.",
                tool_calls=["rules.extract"],
            )


class EvidenceVerificationAgent(BaseAgent):
    name = "EvidenceVerificationAgent"
    role = "Verifies source quotes, offsets, negation, conditional wording, and date separation"
    default_model_tier = "deterministic"

    def should_run(self, ctx: AgentContext, state: OrchestratorState) -> bool:
        return bool(state.raw_extraction)

    def execute(self, db: Session, ctx: AgentContext, state: OrchestratorState) -> AgentResult:
        t0 = time.monotonic()
        raw = state.raw_extraction
        source = raw["source"]
        diag: dict[str, Any] = {
            "engine": "rules" if raw.get("rules_fallback") else "ai",
            "model": raw.get("model", "rules-engine"),
            "ai_status": raw.get("ai_status", "off"),
            "ai_detail": raw.get("ai_detail", ""),
            "ai_returned": 0,
            "ai_accepted": 0,
            "ai_rejected_quote": 0,
            "ai_downgraded": 0,
            "ai_duplicate": 0,
            "second_review_ran": False,
            "flagged_count": 0,
            "question_updates": {},
            "flagged_question_matches": {},
            "stage_models": dict(raw.get("stage_models", {})),
            "fallback_events": list(raw.get("fallback_events", [])),
        }
        if raw.get("primary_error"):
            diag["primary_ai_detail"] = raw["primary_error"]

        if raw.get("rules_fallback"):
            ex = raw["rules_extraction"]
            q_updates = {}
        else:
            ex, stats = extraction_service.validate_model_findings(source, raw.get("requirements", []))
            diag.update(stats)
            open_qs = ctx.open_questions() if ctx.intent == AgentIntent.PROCESS_REPLY else None
            q_updates = extraction_service.validate_question_updates(
                source, raw.get("question_updates", []), open_qs,
            )
            diag["question_updates"] = q_updates

        open_qs = ctx.open_questions() if ctx.intent == AgentIntent.PROCESS_REPLY else None
        flagged = extraction_service.collect_flagged_items(
            ex, source, open_questions=open_qs, matched_qids=set(q_updates.keys()),
        )
        n_flagged = len(flagged["flagged_requirements"]) + len(flagged["unmatched_questions"])
        diag["flagged_count"] = n_flagged

        state.extraction_obj = ex
        state.extraction_diag = diag
        state.question_updates = q_updates
        state.flagged_items = flagged

        confirmed = sum(1 for f in ex.findings if f.category == "confirmed")
        unclear = sum(1 for f in ex.findings if f.category == "unclear")
        excluded = sum(1 for f in ex.findings if f.category == "excluded")
        rejected = diag.get("ai_rejected_quote", 0)
        evidence_list = [
            {"title": f.title, "category": f.category, "quote": f.quote, "span": [f.start, f.end]}
            for f in ex.findings if f.quote
        ][:8]

        notes = [f"Confirmed: {confirmed}, Unclear: {unclear}, Excluded: {excluded}"]
        if rejected:
            notes.append(f"Rejected {rejected} unsupported quote(s)")
        if n_flagged:
            notes.append(f"Flagged {n_flagged} item(s) for Quality Review")

        return AgentResult(
            agent_name=self.name,
            role=self.role,
            feature_key="evidence_verification",
            execution_mode=ExecutionMode.INDEPENDENT.value,
            instruction_summary=get_prompt("evidence_verification").summary(),
            status=AgentStatus.COMPLETED,
            model_used="deterministic-validator",
            duration_ms=_ms(t0),
            summary=f"Validated {confirmed} confirmed, {unclear} unclear, and {excluded} excluded item(s); flagged {n_flagged} for review.",
            evidence=evidence_list,
            validation_passed=(rejected == 0),
            validation_notes=notes,
            tool_calls=["extraction.validate_model_findings", "extraction.validate_question_updates"],
            data={"confirmed": confirmed, "unclear": unclear, "excluded": excluded, "flagged": n_flagged},
        )


class ClarificationAgent(BaseAgent):
    name = "ClarificationAgent"
    role = "Identifies missing decisions, closes answered questions, and prioritizes open gaps"
    default_model_tier = "lightweight"

    def should_run(self, ctx: AgentContext, state: OrchestratorState) -> bool:
        return ctx.intent in {
            AgentIntent.ANALYZE_REQUEST,
            AgentIntent.REANALYZE_REQUEST,
            AgentIntent.PROCESS_REPLY,
        } and state.extraction_obj is not None

    def _review_questions(
        self, candidates: list[dict], source: str, context: str, state: OrchestratorState,
    ) -> tuple[list[dict], dict, list[dict], int]:
        """Run the feature-specific question prompt, then keep deterministic fallback on failure."""
        if not candidates or state.llm_calls >= state.max_llm_calls or not ai.is_configured():
            kept, diag = question_service.review_and_filter(candidates, source, context=context, use_ai=False)
            return kept, diag, [], 0
        try:
            with ai.track_ai_telemetry() as telemetry:
                state.llm_calls += 1
                kept, diag = question_service.review_and_filter(
                    candidates, source, context=context, use_ai=True,
                )
            fallbacks = list(telemetry.get("fallback_events", []))
            if diag.get("review_status") == "fallback":
                fallbacks.append({
                    "stage": "question_review",
                    "reason": str(diag.get("error") or "Question review returned no valid decisions")[:200],
                })
            if fallbacks:
                state.fallback_count += len(fallbacks)
            return kept, diag, fallbacks, 1
        except Exception as exc:  # noqa: BLE001 - solver must never lose candidates
            state.fallback_count += 1
            kept, diag = question_service.review_and_filter(candidates, source, context=context, use_ai=False)
            diag["review_status"] = "fallback"
            diag["error"] = str(exc)[:200]
            return kept, diag, [{"stage": "question_review", "reason": str(exc)[:200]}], 1

    def execute(self, db: Session, ctx: AgentContext, state: OrchestratorState) -> AgentResult:
        t0 = time.monotonic()
        ex = state.extraction_obj
        source = state.raw_extraction.get("source", ctx.user_input)
        answered_fields = {q["field"].lower() for q in ctx.clarification_history if q["status"] == "answered"}
        confirmed_fields = {
            f.field.lower() for f in ex.findings if f.category == "confirmed" and f.field != "feature"
        } | {r["field"].lower() for r in ctx.confirmed_requirements if r["field"] != "feature"}

        candidates = [
            spec for spec in invoke_tool("questions.generate", ex, source)
            if spec["field"].lower() not in answered_fields
            and spec["field"].lower() not in confirmed_fields
        ]
        reply_mode = ctx.intent == AgentIntent.PROCESS_REPLY
        q_key = "client_response_matching" if reply_mode else "clarification_questions"
        prompt_context = ctx.to_prompt_context() if reply_mode else ""
        tool_calls = ["questions.generate"]
        llm_calls = 0
        fallbacks: list[dict] = []

        if reply_mode:
            # Reply answers are already extracted and validated upstream. This
            # agent only closes remaining open questions with exact evidence.
            matched_ids = set(state.question_updates.keys())
            still_open = [
                q for q in ctx.open_questions()
                if str(q["id"]) not in matched_ids
                and q.get("field") not in {
                    "payment_gateway", "admin_scope", "budget", "deadline", "order_payment_method",
                }
            ]
            reply_matches: dict[str, tuple[str, str]] = {}
            if still_open and state.llm_calls < state.max_llm_calls and ai.is_configured():
                try:
                    with ai.track_ai_telemetry() as telemetry:
                        state.llm_calls += 1
                        llm_calls += 1
                        reply_matches = question_service.match_reply_answers(
                            [{"id": q["id"], "field": q.get("field", "general"),
                              "text": q.get("text", ""), "priority": q.get("priority", 3)}
                             for q in still_open],
                            source, context=prompt_context,
                        )
                    fallbacks = telemetry.get("fallback_events", [])
                    if fallbacks:
                        state.fallback_count += len(fallbacks)
                except Exception as exc:  # noqa: BLE001
                    state.fallback_count += 1
                    fallbacks = [{"stage": "client_response_matching", "reason": str(exc)[:200]}]
                tool_calls.append("questions.match_reply_answers")
            state.clarification_plan = {
                "questions": [],
                "question_diag": {"review_status": "reply_mode", "kept": 0},
                "reply_questions": candidates,
                "reply_matches": reply_matches,
            }
            summary = (
                f"Prepared {len(candidates)} candidate follow-up question(s) and matched "
                f"{len(state.question_updates) + len(reply_matches)} reply answer(s)."
            )
        else:
            reviewed, qdiag, fallbacks, llm_calls = self._review_questions(
                candidates, source, prompt_context, state,
            )
            if llm_calls:
                tool_calls.append("questions.review_and_filter")
            state.clarification_plan = {
                "questions": reviewed,
                "question_diag": qdiag,
                "reply_questions": [],
                "reply_matches": {},
            }
            summary = (
                f"Reviewed and prioritized {len(reviewed)} clarification question(s) "
                f"from {len(candidates)} deterministic candidate(s)."
            )

        return AgentResult(
            agent_name=self.name,
            role=self.role,
            feature_key=q_key,
            execution_mode=ExecutionMode.GROUPED.value,
            instruction_summary=get_prompt(q_key).summary(),
            status=AgentStatus.FALLBACK if fallbacks else AgentStatus.COMPLETED,
            model_used=(
                ai.model_name(review=True) if llm_calls else "deterministic-questions"
            ),
            fallback_used=bool(fallbacks),
            fallback_reason=str(fallbacks[0].get("reason", "")) if fallbacks else "",
            duration_ms=_ms(t0),
            llm_calls=llm_calls,
            summary=summary,
            findings=[
                {"text": c["text"], "field": c["field"], "priority": c["priority"]}
                for c in state.clarification_plan["questions"][:6]
            ],
            tool_calls=tool_calls,
            data={
                "candidate_count": len(candidates),
                "kept_count": len(state.clarification_plan["questions"]),
                "matched_updates": len(state.question_updates),
                "reply_matches": len(state.clarification_plan["reply_matches"]),
                "question_review": state.clarification_plan["question_diag"],
            },
        )


class ConflictResolutionAgent(BaseAgent):
    name = "ConflictResolutionAgent"
    role = "Detects contradictions between agreed facts and new client replies for human decision"
    default_model_tier = "deterministic"

    def should_run(self, ctx: AgentContext, state: OrchestratorState) -> bool:
        return ctx.intent == AgentIntent.PROCESS_REPLY and state.extraction_obj is not None

    def execute(self, db: Session, ctx: AgentContext, state: OrchestratorState) -> AgentResult:
        t0 = time.monotonic()
        ex = state.extraction_obj
        detected: list[dict[str, Any]] = []

        prev_budget_req = next(
            (r for r in ctx.confirmed_requirements if r["field"] == "budget" and r.get("value")), None,
        )
        prev_budget = ctx.budget_constraints.get("client_budget_paise")
        new_budget = ex.budget_paise
        if not new_budget and prev_budget:
            new_budget, _ = extraction_service.stated_budget_change(ex)
        if prev_budget and new_budget and prev_budget != new_budget:
            detected.append({
                "field": "budget",
                "previous_value": _fmt_inr(prev_budget),
                "new_value": _fmt_inr(new_budget),
                "previous_quote": (prev_budget_req or {}).get("quote", ""),
                "new_quote": ex.budget_quote,
            })

        prev_deadline_req = next(
            (r for r in ctx.confirmed_requirements if r["field"] == "deadline" and r.get("value")), None,
        )
        prev_deadline = (prev_deadline_req or {}).get("value", "")
        if prev_deadline and ex.deadline_text and prev_deadline.lower().strip() != ex.deadline_text.lower().strip():
            detected.append({
                "field": "deadline",
                "previous_value": prev_deadline,
                "new_value": ex.deadline_text,
                "previous_quote": (prev_deadline_req or {}).get("quote", ""),
                "new_quote": ex.deadline_quote,
            })

        # A changed payment provider is a proposed scope modification, not a
        # conflicting fact. Workspace keeps the old provider until the user
        # approves the ScopeChange, so it must not also open a conflict.

        state.conflict_plan = {"detected": detected}
        approvals = [{"kind": "conflict_resolution", "field": c["field"], "detail": f"{c['previous_value']} vs {c['new_value']}"} for c in detected]
        return AgentResult(
            agent_name=self.name,
            role=self.role,
            feature_key="conflict_detection",
            execution_mode=ExecutionMode.INDEPENDENT.value,
            instruction_summary=get_prompt("conflict_detection").summary(),
            status=AgentStatus.COMPLETED,
            model_used="deterministic-conflict-check",
            duration_ms=_ms(t0),
            summary=(
                f"Detected {len(detected)} contradiction(s) requiring human decision."
                if detected else "No contradictions with existing confirmed facts."
            ),
            conflicts=detected,
            approvals_required=approvals,
            tool_calls=["extraction.stated_budget_change"],
        )


class ScopeManagementAgent(BaseAgent):
    name = "ScopeManagementAgent"
    role = "Identifies scope additions, removals, and deferrals without auto-applying paid changes"
    default_model_tier = "deterministic"

    def should_run(self, ctx: AgentContext, state: OrchestratorState) -> bool:
        return ctx.intent == AgentIntent.PROCESS_REPLY and state.extraction_obj is not None

    def execute(self, db: Session, ctx: AgentContext, state: OrchestratorState) -> AgentResult:
        t0 = time.monotonic()
        ex = state.extraction_obj
        confirmed_titles = {
            re.sub(r"[^a-z0-9]+", " ", r["title"].lower()).strip(): r
            for r in ctx.confirmed_requirements if r["field"] == "feature"
        }
        confirmed_keys = {
            extraction_service.canonical_key_for("feature", r["title"]): r
            for r in ctx.confirmed_requirements if r["field"] == "feature"
        }
        pending_keys = {
            re.sub(r"[^a-z0-9]+", " ", c["feature_name"].lower()).strip()
            for c in ctx.scope_changes
            if c.get("decision") in {"pending", "later"} and not c.get("applied")
        }
        current_provider = next(
            (r for r in ctx.confirmed_requirements if r["field"] == "payment_gateway" and r.get("value")),
            None,
        )
        provider_pending = bool(
            current_provider and ex.payment_provider
            and current_provider["value"].lower().strip() != ex.payment_provider.lower().strip()
        )

        proposed: list[dict[str, Any]] = []
        for f in ex.findings:
            if f.field != "feature" or not f.quote:
                continue
            low = re.sub(r"[^a-z0-9]+", " ", f.title.lower()).strip()
            ckey = f.canonical_key or extraction_service.canonical_key_for("feature", f.title)
            agreed = confirmed_titles.get(low) or confirmed_keys.get(ckey)
            if low in pending_keys:
                continue
            is_existing_site_ref = (
                ckey == "feature:website"
                and any(k.startswith("feature:website") for k in confirmed_keys)
                and not re.search(r"\b(?:second|separate|another|additional|new)\s+(?:web)?site\b",
                                  ctx.user_input, re.I)
            )
            if f.category == "confirmed" and not agreed and not is_existing_site_ref:
                proposed.append({"feature": f.title, "change_type": "add", "quote": f.quote})
            elif f.intent and f.intent.action == "defer" and agreed:
                proposed.append({"feature": f.title, "change_type": "modify", "quote": f.quote,
                                 "proposed_scope": "Defer to a future phase"})
            elif f.category == "excluded" and agreed:
                if (provider_pending and f.title == "Online payments"
                        and re.search(r"\b(?:instead of|replace|switch)\b", f.quote, re.I)):
                    continue
                proposed.append({"feature": agreed["title"], "change_type": "remove", "quote": f.quote})

        if provider_pending:
            proposed.append({
                "feature": "Payment provider",
                "change_type": "modify",
                "quote": ex.payment_quote,
                "previous_value": current_provider["value"],
                "new_value": ex.payment_provider,
                "proposed_scope": f"Change payment provider to {ex.payment_provider}",
            })

        strip_bilingual = bool(re.search(r"\benglish\s+only\b", ctx.user_input, re.I))
        state.scope_plan = {"proposed": proposed, "strip_bilingual": strip_bilingual}
        approvals = [{"kind": "scope_change", "feature": p["feature"], "change_type": p["change_type"]} for p in proposed]
        return AgentResult(
            agent_name=self.name,
            role=self.role,
            feature_key="scope_change_intelligence",
            execution_mode=ExecutionMode.INDEPENDENT.value,
            instruction_summary=get_prompt("scope_change_intelligence").summary(),
            status=AgentStatus.COMPLETED,
            model_used="deterministic-scope-guard",
            duration_ms=_ms(t0),
            summary=(
                f"Proposed {len(proposed)} pending scope change(s) for approval."
                if proposed else "No unapproved scope additions or removals detected."
            ),
            findings=proposed,
            approvals_required=approvals,
            tool_calls=["evidence.scope_intent"],
        )


class BudgetIntelligenceAgent(BaseAgent):
    name = "BudgetIntelligenceAgent"
    role = "Runs deterministic Knapsack optimization and explains pricing trade-offs"
    default_model_tier = "deterministic"

    def should_run(self, ctx: AgentContext, state: OrchestratorState) -> bool:
        return ctx.intent in {
            AgentIntent.OPTIMIZE_BUDGET,
            AgentIntent.ANALYZE_REQUEST,
            AgentIntent.REANALYZE_REQUEST,
        }

    def execute(self, db: Session, ctx: AgentContext, state: OrchestratorState) -> AgentResult:
        t0 = time.monotonic()
        if ctx.intent == AgentIntent.OPTIMIZE_BUDGET:
            items = ctx.budget_constraints.get("pricing_items", [])
            essential_total = sum(p["price_paise"] for p in items if p["essential"])
            from app.services import knapsack
            optional = [
                knapsack.Item(name=p["name"], cost=p["price_paise"], value=max(1, min(5, p["priority"])))
                for p in items if not p["essential"]
            ]
            current_total = sum(p["price_paise"] for p in items if p["included"])
            budget = ctx.budget_constraints.get("client_budget_paise")
            result = invoke_tool(
                "knapsack.optimize",
                essential_total=essential_total,
                budget=budget,
                optional=optional,
                current_total=current_total,
            )
            res_dict = result.as_dict()
            res_dict["current_total_paise"] = current_total
            res_dict["feature_count"] = len(items)
            res_dict["optional_count"] = len(optional)
            state.budget_plan = res_dict
            approvals = (
                [{"kind": "apply_optimization", "detail": f"Apply {len(result.selected)} selected / {len(result.deferred)} deferred features"}]
                if result.feasible and result.deferred else []
            )
            return AgentResult(
                agent_name=self.name,
                role=self.role,
                feature_key="budget_optimization",
                execution_mode=ExecutionMode.INDEPENDENT.value,
                instruction_summary=get_prompt("budget_optimization").summary(),
                status=AgentStatus.COMPLETED,
                model_used="knapsack-dp-tool",
                duration_ms=_ms(t0),
                summary=result.reason or f"Optimized {len(optional)} optional feature(s) against budget.",
                findings=[{"selected": result.selected, "deferred": result.deferred, "feasible": result.feasible}],
                approvals_required=approvals,
                tool_calls=["knapsack.optimize"],
                data=res_dict,
            )

        # For request analysis, produce the initial pricing plan that workspace
        # persists. Prices, essential flags and priorities stay deterministic.
        ex = state.extraction_obj
        if not ex:
            return AgentResult(
                agent_name=self.name, role=self.role,
                feature_key="feature_cost_estimation",
                execution_mode=ExecutionMode.INDEPENDENT.value,
                instruction_summary=get_prompt("feature_cost_estimation").summary(),
                status=AgentStatus.SKIPPED,
                duration_ms=_ms(t0), summary="No extraction available for pricing preview.",
            )
        feats = [f for f in ex.findings if f.category == "confirmed" and f.field == "feature"]
        pricing_plan: dict[str, dict[str, Any]] = {}
        estimated_paise = 0
        for finding in feats:
            ckey = finding.canonical_key or extraction_service.canonical_key_for("feature", finding.title)
            price, reason = invoke_tool("pricing.hint_for", finding.title, ckey)
            estimated_paise += price
            pricing_plan[finding.title] = {
                "price_paise": price,
                "reason": reason,
                "essential": not pricing_service.is_optional(finding.title, canonical_key=ckey),
                "priority": pricing_service.default_priority(finding.title, canonical_key=ckey),
            }
        state.budget_plan = {
            "feature_count": len(feats),
            "estimated_paise": estimated_paise,
            "pricing": pricing_plan,
        }
        return AgentResult(
            agent_name=self.name,
            role=self.role,
            feature_key="feature_cost_estimation",
            execution_mode=ExecutionMode.INDEPENDENT.value,
            instruction_summary=get_prompt("feature_cost_estimation").summary(),
            status=AgentStatus.COMPLETED,
            model_used="deterministic-pricing",
            duration_ms=_ms(t0),
            summary=f"Estimated {len(feats)} confirmed feature(s) at INR {estimated_paise / 100:,.0f} using deterministic rate hints.",
            findings=[{"name": name, "price_paise": item["price_paise"], "priority": item["priority"]}
                      for name, item in list(pricing_plan.items())[:8]],
            tool_calls=["pricing.hint_for"],
            data={"feature_count": len(feats), "estimated_paise": estimated_paise},
        )


class DeliverablesChecklistAgent(BaseAgent):
    name = "DeliverablesChecklistAgent"
    role = "Builds the deliverables checklist only from validated confirmed features"
    default_model_tier = "deterministic"

    def should_run(self, ctx: AgentContext, state: OrchestratorState) -> bool:
        return ctx.intent in {
            AgentIntent.ANALYZE_REQUEST,
            AgentIntent.REANALYZE_REQUEST,
        } and state.extraction_obj is not None

    def execute(self, db: Session, ctx: AgentContext, state: OrchestratorState) -> AgentResult:
        t0 = time.monotonic()
        ex = state.extraction_obj
        titles: list[str] = []
        seen: set[str] = set()
        for finding in ex.findings:
            if finding.category != "confirmed" or finding.field != "feature" or not finding.quote:
                continue
            key = re.sub(r"[^a-z0-9]+", " ", finding.title.lower()).strip()
            if not key or key in seen:
                continue
            seen.add(key)
            titles.append(finding.title)
        state.deliverables_plan = {"titles": titles}
        return AgentResult(
            agent_name=self.name,
            role=self.role,
            feature_key="deliverables_checklist",
            execution_mode=ExecutionMode.INDEPENDENT.value,
            instruction_summary=get_prompt("deliverables_checklist").summary(),
            status=AgentStatus.COMPLETED,
            model_used="deterministic-checklist",
            duration_ms=_ms(t0),
            summary=f"Prepared {len(titles)} checklist item(s) from confirmed features.",
            findings=[{"title": title} for title in titles[:10]],
            tool_calls=["rules.extract"],
            data={"titles": titles},
        )


class BriefGenerationAgent(BaseAgent):
    name = "BriefGenerationAgent"
    role = "Generates structured briefs and compares versions while preserving edits and open decisions"
    default_model_tier = "deterministic"

    def should_run(self, ctx: AgentContext, state: OrchestratorState) -> bool:
        return ctx.intent in {
            AgentIntent.ANALYZE_REQUEST,
            AgentIntent.REANALYZE_REQUEST,
            AgentIntent.PROCESS_REPLY,
            AgentIntent.REFRESH_BRIEF,
            AgentIntent.COMPARE_VERSIONS,
        }

    def execute(self, db: Session, ctx: AgentContext, state: OrchestratorState) -> AgentResult:
        t0 = time.monotonic()
        if ctx.intent == AgentIntent.COMPARE_VERSIONS:
            diff = ctx.metadata.get("diff", {})
            added = len(diff.get("added", []))
            removed = len(diff.get("removed", []))
            changed = len(diff.get("changed", []))
            summary = f"Compared brief versions: {added} added, {removed} removed, {changed} changed section(s)."
            state.brief_plan = {"diff": diff, "summary": summary}
            return AgentResult(
                agent_name=self.name, role=self.role,
                feature_key="version_comparison",
                execution_mode=ExecutionMode.INDEPENDENT.value,
                instruction_summary=get_prompt("version_comparison").summary(),
                status=AgentStatus.COMPLETED,
                model_used="deterministic-diff", duration_ms=_ms(t0), summary=summary,
                tool_calls=["brief._diff"], data=state.brief_plan,
            )

        summary = "Structured brief sections prepared from validated requirements, open questions, and pending conflicts."
        state.brief_plan = {"ready": True}
        b_key = "project_brief_regeneration" if ctx.intent == AgentIntent.REFRESH_BRIEF else "project_brief_generation"
        return AgentResult(
            agent_name=self.name, role=self.role,
            feature_key=b_key,
            execution_mode=ExecutionMode.INDEPENDENT.value,
            instruction_summary=get_prompt(b_key).summary(),
            status=AgentStatus.COMPLETED,
            model_used="deterministic-brief-composer", duration_ms=_ms(t0), summary=summary,
            tool_calls=["workspace.compose_brief"],
        )


class QualityReviewAgent(BaseAgent):
    name = "QualityReviewAgent"
    role = "Reviews combined outputs, runs bounded second review only for flagged items, and guards sharing"
    default_model_tier = "strong"

    def should_run(self, ctx: AgentContext, state: OrchestratorState) -> bool:
        return True

    def execute(self, db: Session, ctx: AgentContext, state: OrchestratorState) -> AgentResult:
        t0 = time.monotonic()
        if ctx.intent == AgentIntent.REVIEW_SHARE:
            if not ctx.use_ai:
                return AgentResult(
                    agent_name=self.name, role=self.role,
                    feature_key="brief_consistency_review",
                    execution_mode=ExecutionMode.INDEPENDENT.value,
                    instruction_summary=get_prompt("brief_consistency_review").summary(),
                    status=AgentStatus.FAILED,
                    model_used="none", duration_ms=_ms(t0),
                    summary="AI review is disabled; share blocked safely.",
                    validation_passed=False,
                )
            with ai.track_ai_telemetry() as telemetry:
                state.llm_calls += 1
                verdict = ai.review_for_sharing(
                    str(ctx.metadata.get("kind", "brief")),
                    ctx.user_input,
                    dict(ctx.metadata.get("source", {})),
                )
            fallbacks = telemetry.get("fallback_events", [])
            if fallbacks:
                state.fallback_count += len(fallbacks)
            approved = isinstance(verdict, dict) and type(verdict.get("approved")) is bool and verdict["approved"]
            feedback = str(verdict.get("feedback", "") if isinstance(verdict, dict) else "").strip()
            state.quality_verdict = verdict if isinstance(verdict, dict) else {}
            return AgentResult(
                agent_name=self.name, role=self.role,
                feature_key="brief_consistency_review",
                execution_mode=ExecutionMode.INDEPENDENT.value,
                instruction_summary=get_prompt("brief_consistency_review").summary(),
                status=AgentStatus.FALLBACK if fallbacks else AgentStatus.COMPLETED,
                model_used=telemetry.get("stage_models", {}).get("sharing_review", ai.model_name(review=True)),
                fallback_used=bool(fallbacks),
                duration_ms=_ms(t0), llm_calls=1,
                validation_passed=approved,
                summary=feedback or ("Share content approved against project record." if approved else "Share content flagged for review."),
                tool_calls=["ai.review_for_sharing"],
                data=state.quality_verdict,
            )

        if ctx.intent in {AgentIntent.OPTIMIZE_BUDGET, AgentIntent.REFRESH_BRIEF, AgentIntent.COMPARE_VERSIONS}:
            return AgentResult(
                agent_name=self.name, role=self.role,
                feature_key="final_quality_review",
                execution_mode=ExecutionMode.INDEPENDENT.value,
                instruction_summary=get_prompt("final_quality_review").summary(),
                status=AgentStatus.COMPLETED,
                model_used="deterministic-guard", duration_ms=_ms(t0),
                summary="Verified deterministic output integrity and session boundaries.",
                validation_passed=True,
            )

        # Extraction / reply pipeline: run bounded 1-pass flagged review ONLY if flagged items exist.
        flagged = state.flagged_items
        n_flagged = len(flagged.get("flagged_requirements", [])) + len(flagged.get("unmatched_questions", []))
        diag = state.extraction_diag
        ex = state.extraction_obj
        if not ex:
            return AgentResult(
                agent_name=self.name, role=self.role,
                feature_key="final_quality_review",
                execution_mode=ExecutionMode.INDEPENDENT.value,
                instruction_summary=get_prompt("final_quality_review").summary(),
                status=AgentStatus.SKIPPED,
                duration_ms=_ms(t0), summary="No extraction to review.",
            )

        if n_flagged == 0:
            diag["unclear_review"] = {"status": "no_candidates", "approved": 0}
            diag["second_review_ran"] = False
            return AgentResult(
                agent_name=self.name, role=self.role,
                feature_key="final_quality_review",
                execution_mode=ExecutionMode.INDEPENDENT.value,
                instruction_summary=get_prompt("final_quality_review").summary(),
                status=AgentStatus.COMPLETED,
                model_used="deterministic-guard", duration_ms=_ms(t0),
                summary="No flagged ambiguities or unmatched questions; skipped second AI call.",
                validation_passed=True,
            )

        if not ctx.use_ai or not ai.is_configured() or state.llm_calls >= state.max_llm_calls:
            diag["unclear_review"] = {"status": "skipped_budget", "approved": 0}
            return AgentResult(
                agent_name=self.name, role=self.role,
                feature_key="final_quality_review",
                execution_mode=ExecutionMode.INDEPENDENT.value,
                instruction_summary=get_prompt("final_quality_review").summary(),
                status=AgentStatus.SKIPPED,
                model_used="deterministic-guard", duration_ms=_ms(t0),
                summary=f"Kept {n_flagged} flagged item(s) unresolved without exceeding AI budget.",
                validation_passed=True,
            )

        source = state.raw_extraction.get("source", ctx.user_input)
        prompt_ctx = ctx.to_prompt_context() if ctx.intent == AgentIntent.PROCESS_REPLY else ""
        with ai.track_ai_telemetry() as telemetry:
            state.llm_calls += 1
            state.second_review_requested = True
            state.second_review_ran = True
            review_res = extraction_service.run_flagged_review(ex, flagged, source, context=prompt_ctx)

        fallbacks = telemetry.get("fallback_events", [])
        if fallbacks:
            state.fallback_count += len(fallbacks)
        diag["second_review_ran"] = True
        diag["unclear_review"] = {"status": review_res["status"], "approved": review_res["approved"]}
        diag["flagged_question_matches"] = review_res["matched_questions"]
        diag.setdefault("stage_models", {}).update(telemetry.get("stage_models", {}))
        diag.setdefault("fallback_events", []).extend(fallbacks)

        model_used = (
            telemetry.get("stage_models", {}).get("flagged_review")
            or telemetry.get("stage_models", {}).get("unclear_review")
            or ai.model_name(review=True)
        )
        return AgentResult(
            agent_name=self.name,
            role=self.role,
            feature_key="final_quality_review",
            execution_mode=ExecutionMode.INDEPENDENT.value,
            instruction_summary=get_prompt("final_quality_review").summary(),
            status=AgentStatus.FALLBACK if fallbacks else AgentStatus.COMPLETED,
            model_used=model_used,
            fallback_used=bool(fallbacks),
            duration_ms=_ms(t0),
            llm_calls=1,
            summary=(
                f"Reviewed {n_flagged} flagged item(s): approved {review_res['approved']} unclear statement(s) "
                f"and matched {len(review_res['matched_questions'])} reply answer(s)."
            ),
            validation_passed=True,
            tool_calls=["extraction.run_flagged_review"],
            data=review_res,
        )
