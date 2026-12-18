"""Project workspace business logic.

Routers stay thin; every state transition lives here so it can be tested
directly and so transactions are easy to keep consistent.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    BriefVersion, ClientResponse, Conflict, Deliverable, PricingFeature, Project,
    Question, RequestSnapshot, Requirement, ScopeChange,
)
from app.services import extraction as extraction_service
from app.services import intake as intake_service
from app.services import pricing as pricing_service
from app.services import questions as question_service
from app.services import currency
from app.services.input_guard import mask_directives
from app.services.evidence import classify_modifier, scope_intent, validate_quote
from app.services import rules

DESIGN_WORDS = re.compile(
    r"\b(white|black|dark|light|blue|green|red|orange|purple|grey|gray|colour|color|brand|logo"
    r"|minimal|clean|modern|elegant|font|typography|style|theme|reference|figma|inspiration"
    r"|white[- ]label|palette)\b",
    re.I,
)
DONE_WORDS = re.compile(r"\b(launch|go[- ]live|handover|hand over|deploy\w*|sign[- ]?off|acceptance)\b", re.I)
ADMIN_WORDS = re.compile(r"\b(manage|add|edit|view|upload|approve|orders|products|customers|users|inventory)\b", re.I)
MOBILE_WORDS = re.compile(r"\b(responsive|android|ios|mobile|tablet|desktop)\b", re.I)
ORDER_PAYMENT_QUESTION = re.compile(
    r"\bcash on delivery\b|\bpayment method\b|\bhow\b[^?]*\bpay\b|\bcomplete (?:their|the) orders\b", re.I,
)

# Removing a capability also retires the question it caused.
FEATURE_QUESTION_FIELDS = {
    "admin dashboard": "admin_scope",
    "admin panel": "admin_scope",
    "mobile support": "mobile_platform",
    "mobile app": "mobile_platform",
    "online payments": "payment_gateway",
}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _next_seq(db: Session, model, project_id: str) -> int:
    current = db.scalar(
        select(func.max(model.seq)).where(model.project_id == project_id)
    )
    return (current or 0) + 1


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def _find_pricing(db: Session, project_id: str, name: str) -> PricingFeature | None:
    rows = db.scalars(select(PricingFeature).where(PricingFeature.project_id == project_id)).all()
    target = _norm(name)
    for row in rows:
        if _norm(row.name) == target:
            return row
    for row in rows:
        rn = _norm(row.name)
        if rn and (rn in target or target in rn):
            return row
    return None


def _sentence_with(text: str, pattern: re.Pattern) -> tuple[str, int] | None:
    for m in re.finditer(r"[^.!?\n]+[.!?]?", text):
        match = pattern.search(m.group(0))
        if match and classify_modifier(text, m.start() + match.start(), m.start() + match.end()) == "plain":
            return m.group(0).strip(), m.start()
    return None


# ---------------------------------------------------------------------------
# analysis
# ---------------------------------------------------------------------------

def analyze_request(db: Session, project: Project, text: str, origin: str = "paste",
                    use_ai: bool = True,
                    progress_cb: Callable[[str, str], None] | None = None) -> dict:
    """Store an immutable snapshot and rebuild the requirement set."""
    text = text.strip()
    if not text:
        raise ValueError("The request cannot be empty.")

    prev_snap = db.scalars(
        select(RequestSnapshot).where(RequestSnapshot.project_id == project.id).order_by(RequestSnapshot.seq.desc())
    ).first()
    unchanged_reanalyze = (
        origin == "reanalyze"
        and prev_snap is not None
        and prev_snap.text.strip() == text
        and project.analysis_state == "done"
    )
    existing_open_before = db.scalars(
        select(Question).where(
            Question.project_id == project.id, Question.status != "answered", Question.origin != "manual"
        )
    ).all() if unchanged_reanalyze else []

    snapshot = RequestSnapshot(
        project_id=project.id,
        seq=_next_seq(db, RequestSnapshot, project.id),
        text=text,
        origin=origin,
    )
    prior_reviewed = db.scalars(select(Requirement).where(
        Requirement.snapshot_id == prev_snap.id,
        Requirement.status == "active", Requirement.origin == extraction_service.REVIEWED_UNCLEAR,
    )).all() if unchanged_reanalyze else []
    # Do not hold SQLite's writer lock during the external model request.
    from app.agents.base import AgentIntent
    from app.agents.intake_pipeline import intake_pipeline
    from app.agents.orchestrator import orchestrator

    # Serial gate: the intake pipeline must finish before the parallel
    # orchestrator stages start. A rejection stops the chain here.
    from app.services.semantic_writes import prepare
    prepare(db, project)
    intake_decision, intake_meta = intake_pipeline.run(text, use_ai=use_ai)
    if intake_decision.status in {intake_service.INSUFFICIENT, intake_service.INVALID}:
        raise intake_service.RequestRejected(
            intake_decision.status,
            intake_decision.reason,
            intake_decision.suggestion,
        )

    intent = AgentIntent.REANALYZE_REQUEST if origin == "reanalyze" else AgentIntent.ANALYZE_REQUEST
    try:
        _run_row, orch_state = orchestrator.run(
            db, project, project.session_id, intent, text,
            origin=origin, use_ai=use_ai, progress_cb=progress_cb,
        )
    except Exception:
        project.analysis_state = "failed"
        project.analysis_error = "Analysis failed before producing a result."
        db.commit()
        raise

    ex, diag = orch_state.extraction_obj, orch_state.extraction_diag
    currency.normalize_budget(ex, project.currency)
    diag["agent_run_id"] = _run_row.id
    diag["selected_agents"] = orch_state.selected_agents
    diag["intake"] = {
        "classification": intake_decision.status,
        "engine": intake_meta.get("engine", "deterministic"),
        "fallback_used": bool(intake_meta.get("fallback_used")),
    }

    db.add(snapshot)
    db.flush()

    # Preserve client answers: questions already answered survive a re-analysis.
    answered = db.scalars(
        select(Question).where(Question.project_id == project.id, Question.status == "answered")
    ).all()
    answered_fields = {_norm(q.field) for q in answered}

    keep_existing_questions = bool(
        unchanged_reanalyze and existing_open_before and diag.get("ai_status") == "ok"
    )
    if not keep_existing_questions:
        db.query(Question).filter(
            Question.project_id == project.id, Question.status != "answered",
            Question.origin != "manual",
        ).delete(synchronize_session=False)
    # Keep historical evidence and later client answers when the original changes.
    db.query(Requirement).filter(
        Requirement.project_id == project.id,
        Requirement.response_id.is_(None),
        Requirement.origin != "manual",
    ).update({"status": "superseded"}, synchronize_session=False)
    db.flush()

    request_requirements = []
    prior_by_evidence = {(r.field, r.title, r.quote): r for r in prior_reviewed}
    for f in ex.findings:
        if _norm(f.field) in answered_fields and f.field != "feature" and f.category == "confirmed":
            continue
        previous = prior_by_evidence.get((f.field, f.title, f.quote))
        keep_review = f.category == "unclear" and previous is not None and (
            diag.get("ai_status") != "ok" or diag.get("unclear_review", {}).get("status") == "unavailable"
        )
        req = Requirement(
            project_id=project.id,
            snapshot_id=snapshot.id,
            field=f.field,
            title=f.title[:300],
            value=(f.value or "")[:2000],
            category=f.category,
            quote=f.quote,
            quote_start=f.start,
            quote_end=f.end,
            explanation=previous.explanation if keep_review else f.explanation,
            origin=previous.origin if keep_review else (
                "scope_review" if f.intent and f.category == "unclear"
                and f.origin not in {extraction_service.REVIEWED_UNCLEAR, extraction_service.REJECTED_UNCLEAR}
                else f.origin
            ),
            confidence=f.confidence,
        )
        db.add(req)
        request_requirements.append(req)
    db.flush()

    reconcile_request_scope(db, project)

    # Deliverables come from the DeliverablesChecklistAgent's validated plan
    # (confirmed features only). Fall back to the same filter if unavailable.
    existing_deliverables = {_norm(d.text) for d in db.scalars(
        select(Deliverable).where(Deliverable.project_id == project.id)).all()}
    planned_titles = (orch_state.deliverables_plan or {}).get("titles")
    if planned_titles is None:
        planned_titles = [
            f.title for f in ex.findings
            if f.category == "confirmed" and f.field == "feature" and f.quote
        ]
    for title in planned_titles:
        if _norm(title) in existing_deliverables:
            continue
        db.add(Deliverable(project_id=project.id, text=title[:300], origin="confirmed"))
        existing_deliverables.add(_norm(title))

    # Questions come from the ClarificationAgent's validated feature output.
    # Workspace only de-duplicates against answers already persisted.
    if not keep_existing_questions:
        existing_texts = {_norm(q.text) for q in answered}
        confirmed_fields = {
            _norm(f.field) for f in ex.findings if f.category == "confirmed" and f.field != "feature"
        }
        plan = orch_state.clarification_plan or {}
        reviewed = plan.get("questions")
        if reviewed is None:
            reviewed = question_service.generate(ex, text)
            qdiag = {"review_status": "deterministic_fallback", "kept": len(reviewed), "dropped": 0,
                     "rewritten": 0, "added": 0, "details": []}
        else:
            qdiag = plan.get("question_diag", {})
        reviewed = [
            spec for spec in reviewed
            if _norm(spec["text"]) not in existing_texts
            and _norm(spec["field"]) not in answered_fields
            and _norm(spec["field"]) not in confirmed_fields
        ]
        diag["question_review"] = qdiag
        code_no = db.scalar(select(func.count(Question.id)).where(Question.project_id == project.id)) or 0
        for spec in reviewed:
            if _norm(spec["text"]) in existing_texts:
                continue
            code_no += 1
            linked = question_service.source_requirement(spec, request_requirements)
            db.add(Question(
                project_id=project.id,
                code=f"Q{code_no}",
                text=spec["text"],
                field=spec["field"],
                priority=spec["priority"],
                origin="hybrid",
                requirement_id=linked.id if linked else None,
            ))
            existing_texts.add(_norm(spec["text"]))
    else:
        diag["question_review"] = {"review_status": "preserved_unchanged", "kept": len(existing_open_before)}
        # Bring older checklists up to date without regenerating their questions.
        existing = db.scalars(select(Question).where(Question.project_id == project.id)).all()
        for q in existing_open_before:
            old_template = question_service.MISSING_LIBRARY.get(q.field)
            if q.field in {"definition_of_done", "acceptance_criteria"} and old_template and q.text == old_template[0]:
                q.text = question_service.TEMPLATES[q.field]
        known_fields = {q.field for q in existing}
        known_texts = {_norm(q.text) for q in existing}
        code_no = len(existing)
        for spec in question_service.generate(ex, text):
            if not spec.get("feature_detail") or spec["field"] in known_fields or _norm(spec["text"]) in known_texts:
                continue
            linked = question_service.source_requirement(spec, request_requirements)
            if not linked:
                continue
            code_no += 1
            db.add(Question(
                project_id=project.id, code=f"Q{code_no}", text=spec["text"],
                field=spec["field"], priority=spec["priority"], origin="hybrid",
                requirement_id=linked.id,
            ))
            known_fields.add(spec["field"])

    if ex.budget_paise is not None and project.budget_source != "manual" and "budget" not in answered_fields:
        project.client_budget_paise = ex.budget_paise
        project.budget_source = "client"

    if (ex.budget_paise is None and project.budget_source == "client"
            and "budget" not in answered_fields
            and any(f.field == "budget" and f.category == "unclear" for f in ex.findings)):
        project.client_budget_paise = None

    if progress_cb:
        progress_cb("finalizing", "Building pricing and project brief…")
    project.status = "analyzed"
    project.analysis_state = "done"
    project.analysis_error = diag.get("ai_detail", "") if diag.get("ai_status") == "failed" else ""
    project.last_model = (diag.get("model") or "") if diag.get("ai_status") == "ok" else "rules-engine"
    db.commit()

    ensure_pricing(db, project, (orch_state.budget_plan or {}).get("pricing"))
    _strip_bilingual_if_english_only(db, project, text)
    refresh_brief(db, project, progress_cb=progress_cb)
    return diag


# ---------------------------------------------------------------------------
# client responses
# ---------------------------------------------------------------------------

def reconcile_request_scope(db: Session, project: Project) -> None:
    """Keep derived outputs consistent when the original request is replaced."""
    db.flush()
    active = db.scalars(select(Requirement).where(
        Requirement.project_id == project.id, Requirement.status == "active",
        Requirement.category == "confirmed",
    )).all()
    features = {_norm(r.title): r for r in active if r.field == "feature"}
    features_by_ckey = {
        extraction_service.canonical_key_for("feature", r.title): r
        for r in active if r.field == "feature"
    }
    for deliverable in db.scalars(select(Deliverable).where(Deliverable.project_id == project.id)):
        if _norm(deliverable.text) in features:
            deliverable.origin = "confirmed"
        elif deliverable.origin == "confirmed":
            if not deliverable.done and rules.COLLECTIVE_SITE_REFERENCE.fullmatch(deliverable.text):
                db.delete(deliverable)
            else:
                deliverable.origin = "proposed"
    for price in db.scalars(select(PricingFeature).where(PricingFeature.project_id == project.id)):
        if price.origin != "estimate" and not price.requirement_id:
            continue
        requirement = features.get(_norm(price.name))
        if not requirement and not rules.COLLECTIVE_SITE_REFERENCE.fullmatch(price.name):
            requirement = features_by_ckey.get(extraction_service.canonical_key_for("feature", price.name))
        if requirement:
            price.requirement_id = requirement.id
            if price.archived:
                price.archived = False
                price.included = True
                price.essential = not pricing_service.is_optional(requirement.title)
        else:
            price.archived = True
            price.included = False
            price.essential = False
    if project.budget_source == "client" and not any(r.field == "budget" for r in active):
        project.client_budget_paise = None
        project.budget_source = "unknown"


def _answer_for(question_row: Question, ex, text: str, *, use_rule_matching: bool, currency_code: str = "INR") -> tuple[str, str] | None:
    field = question_row.field

    if field == "budget" and ex.budget_paise:
        return currency.format_amount(ex.budget_paise, currency_code), ex.budget_quote
    if field == "deadline" and ex.deadline_text:
        return ex.deadline_text, ex.deadline_quote
    if field == "payment_gateway" and ex.payment_provider:
        return ex.payment_provider, ex.payment_quote
    if field in {"order_flow", "payment_method", "order_payment", "payment_flow"} and ORDER_PAYMENT_QUESTION.search(question_row.text):
        for finding in ex.findings:
            if finding.field == "order_payment_method" and finding.category == "confirmed":
                return finding.value, finding.quote
    if field == "admin_scope" and any(
        f.title == "Admin dashboard" and f.category != "confirmed" for f in ex.findings
    ):
        return None

    for finding in ex.findings:
        if finding.category != "confirmed" or not finding.quote:
            continue
        if field == "feature" and _norm(finding.title) not in _norm(question_row.text):
            continue
        if _norm(finding.field) == _norm(field):
            return (finding.value or finding.title), finding.quote

    if not use_rule_matching:
        return None
    if field == "design_direction":
        hit = _sentence_with(text, DESIGN_WORDS)
        if hit:
            return hit[0][:300], hit[0]
    if field == "definition_of_done" or field == "acceptance_criteria":
        hit = _sentence_with(text, DONE_WORDS)
        if hit and not any(f.field == "budget" and f.quote in hit[0] for f in ex.findings if f.quote):
            return hit[0][:300], hit[0]
    if field == "admin_scope":
        # Only a sentence that is actually about the admin area answers this;
        # "add Google login" is not an admin capability.
        if re.search(r"\badmin", text, re.I):
            for m in re.finditer(r"[^.!?\n]+[.!?]?", text):
                sentence = m.group(0).strip()
                admin = re.search(r"\badmin(?:istrator)?\b", sentence, re.I)
                if not admin:
                    continue
                if scope_intent(text, m.start() + admin.start(), m.start() + admin.end()).category != "confirmed":
                    continue
                if ADMIN_WORDS.search(sentence):
                    return sentence[:300], sentence
    if field == "mobile_platform":
        hit = _sentence_with(text, MOBILE_WORDS)
        if hit:
            return hit[0][:300], hit[0]
    return None


def _same_feature(a: str, b: str) -> bool:
    key = extraction_service.canonical_key_for("feature", a)
    return _norm(a) == _norm(b) or (
        key != "feature:website" and key == extraction_service.canonical_key_for("feature", b)
    )


def _matching_exclusion(question: Question, linked: Requirement | None, findings):
    for finding in findings:
        if finding.category != "excluded" or not finding.intent or finding.intent.action != "exclude":
            continue
        scope_fields = {"feature", "scope_detail"}
        if linked and linked.field in scope_fields and finding.field in scope_fields and _same_feature(linked.title, finding.title):
            return finding
        if question.field in scope_fields and finding.field in scope_fields and re.search(
            rf"\b{re.escape(_norm(finding.title))}\b", _norm(question.text),
        ):
            return finding
        if (question.field == finding.field == "payment_gateway" and linked
                and linked.field == "payment_gateway" and _norm(linked.value) == _norm(finding.value)):
            return finding
    return None


ANSWER_FIELDS = {
    "budget", "deadline", "payment_gateway", "page_count", "hosting", "content_ownership",
    "acceptance_criteria", "definition_of_done", "design_direction", "performance_target",
    "security_requirements", "integrations", "admin_scope", "mobile_platform", "maintenance",
    "order_payment_method",
}

FIELD_TITLES = {
    "budget": "Client budget",
    "deadline": "Delivery deadline",
    "payment_gateway": "Payment provider",
    "page_count": "Page count",
    "hosting": "Hosting and domain",
    "content_ownership": "Content ownership",
    "acceptance_criteria": "Acceptance criteria",
    "definition_of_done": "Definition of done",
    "design_direction": "Design direction",
    "performance_target": "Performance target",
    "security_requirements": "Security requirements",
    "integrations": "Integrations",
    "admin_scope": "Admin dashboard scope",
    "mobile_platform": "Mobile support scope",
    "maintenance": "Maintenance",
    "order_payment_method": "Order payment method",
}


def _apply_answer(db: Session, project: Project, field: str, value: str, quote: str,
                  response_id: str) -> None:
    """Turn a matched answer into a confirmed working requirement.

    The original analysis is preserved as superseded rows, so the review page
    still shows what the first message said, while the brief reads the answer.
    """
    if field not in ANSWER_FIELDS:
        return
    stored_value = value[:2000]
    if field == "budget":
        amount, _mismatch = currency.quoted_amount(quote or value, project.currency)
        if amount is None:
            return
        stored_value = currency.format_amount(amount, project.currency)
        if project.budget_source != "manual":
            project.client_budget_paise = amount
            project.budget_source = "client"
    rows = db.scalars(select(Requirement).where(
        Requirement.project_id == project.id, Requirement.field == field,
    ).order_by(Requirement.created_at)).all()

    for row in rows:
        row.status = "superseded"
    response = db.get(ClientResponse, response_id) if response_id else None
    start = response.text.find(quote) if response and quote else -1
    db.add(Requirement(
        project_id=project.id, field=field,
        title=FIELD_TITLES.get(field, field.replace("_", " ").title()),
        value=stored_value, category="confirmed", quote=quote,
        quote_start=start, quote_end=start + len(quote) if start >= 0 else -1,
        explanation="Confirmed by a later clarification answer.",
        origin="reply", response_id=response_id, confidence=0.9,
    ))


def _strip_bilingual_if_english_only(db: Session, project: Project, text: str) -> None:
    """When English-only launch is confirmed (e.g. Tamil deferred), remove 'bilingual' from active scope & pricing."""
    if not re.search(r"\benglish\s+only\b", text, re.I):
        return
    clean = lambda s: re.sub(r"\s+", " ", re.sub(r"\bbilingual\b", "", s, flags=re.I)).strip(" -:")
    changed = False
    for req in db.scalars(select(Requirement).where(
        Requirement.project_id == project.id, Requirement.status == "active", Requirement.category == "confirmed"
    )).all():
        if re.search(r"\bbilingual\b", req.title, re.I):
            new_title = clean(req.title)
            if new_title:
                req.title = new_title[:1].upper() + new_title[1:]
                changed = True
    for deliv in db.scalars(select(Deliverable).where(Deliverable.project_id == project.id)).all():
        if re.search(r"\bbilingual\b", deliv.text, re.I):
            new_text = clean(deliv.text)
            if new_text:
                deliv.text = new_text[:1].upper() + new_text[1:]
                changed = True
    for pf in db.scalars(select(PricingFeature).where(PricingFeature.project_id == project.id)).all():
        if re.search(r"\bbilingual\b", pf.name, re.I):
            new_name = clean(pf.name)
            if new_name:
                pf.name = new_name[:1].upper() + new_name[1:]
                changed = True
    if changed:
        db.commit()


def _build_reply_context(db: Session, project: Project) -> str:
    snap = db.scalars(
        select(RequestSnapshot).where(RequestSnapshot.project_id == project.id).order_by(RequestSnapshot.seq.desc())
    ).first()
    active = db.scalars(
        select(Requirement).where(Requirement.project_id == project.id, Requirement.status == "active")
    ).all()
    open_qs = db.scalars(
        select(Question).where(Question.project_id == project.id, Question.status == "open", Question.dismissed.is_(False))
    ).all()
    lines = []
    if snap:
        lines.append("<original_brief>\n" + snap.text[:1500] + "\n</original_brief>")
    if active:
        scope_lines = [
            f"- [{r.id}] ({r.category}) {r.field}: {r.title}" + (f" = {r.value}" if r.value else "")
            for r in active[:25]
        ]
        lines.append("<current_scope>\n" + "\n".join(scope_lines) + "\n</current_scope>")
    if open_qs:
        q_lines = [f"- question_id={q.id} ({q.code}, field={q.field}): {q.text}" for q in open_qs[:15]]
        lines.append("<open_questions>\n" + "\n".join(q_lines) + "\n</open_questions>")
    return "\n".join(lines)


def process_response(db: Session, project: Project, text: str, use_ai: bool = True,
                     progress_cb: Callable[[str, str], None] | None = None,
                     source_metadata: dict | None = None,
                     target_question_id: str | None = None,
                     target_answer: str | None = None,
                     revision_meta: dict | None = None,
                     defer_brief: bool = False) -> dict:
    text = text.strip()
    if not text:
        raise ValueError("The client response cannot be empty.")

    response = ClientResponse(
        project_id=project.id,
        seq=_next_seq(db, ClientResponse, project.id),
        text=text,
    )
    open_questions = db.scalars(
        select(Question).where(Question.project_id == project.id, Question.status == "open")
    ).all()
    target_question = None
    if target_question_id:
        target_question = db.get(Question, target_question_id)
        if not target_question or target_question.project_id != project.id or target_question.dismissed:
            raise ValueError("The target clarification is unavailable.")
        if target_answer is None or not target_answer.strip():
            raise ValueError("The target clarification answer cannot be empty.")
        open_questions = [target_question]
    from app.agents.base import AgentIntent
    from app.agents.orchestrator import orchestrator

    text = mask_directives(text)
    from app.services.semantic_writes import prepare
    prepare(db, project)
    _run_row, orch_state = orchestrator.run(
        db, project, project.session_id, AgentIntent.PROCESS_REPLY, text,
        use_ai=use_ai, progress_cb=progress_cb,
        metadata={"target_question_id": target_question_id} if target_question_id else None,
    )
    reply_decisions = orch_state.response_decisions
    reply_meta = orch_state.response_decision_meta
    ex, diag = orch_state.extraction_obj, orch_state.extraction_diag
    currency.normalize_budget(ex, project.currency)
    diag["agent_run_id"] = _run_row.id
    diag["selected_agents"] = orch_state.selected_agents
    diag["response_matching"] = {
        "status": reply_meta.get("status"),
        "engine": reply_meta.get("engine"),
        "decided": reply_meta.get("decided", 0),
        "fallback_used": bool(reply_meta.get("fallback_used")),
    }
    ai_authoritative = diag.get("ai_status") == "ok"
    reply_ai_authoritative = reply_meta.get("status") == "ok"
    db.add(response)
    db.flush()
    if revision_meta:
        db.info.setdefault("revision_meta", {}).update(revision_meta)
    project.analysis_error = diag.get("ai_detail", "") if diag.get("ai_status") == "failed" else ""
    project.last_model = diag.get("model") or "rules-engine"

    answered: list[dict] = []
    conflicts: list[dict] = []
    changes: list[dict] = []
    current_provider = db.scalars(select(Requirement).where(
        Requirement.project_id == project.id, Requirement.field == "payment_gateway",
        Requirement.category == "confirmed", Requirement.status == "active",
    )).first()
    provider_change = _propose_provider_change(db, project, response, ex, current_provider)
    if provider_change:
        changes.append(provider_change)
    provider_pending = bool(provider_change or (current_provider and ex.payment_provider
                            and _norm(ex.payment_provider) != _norm(current_provider.value)))

    # ---- 1. match answers to open questions ----------------------------
    exclusion_answers = set()

    def record_answer(q, value, quote):
        q.status = "answered"
        q.answer = value
        q.answer_quote = quote
        q.answer_response_id = response.id
        q.answered_at = _now()
        answered.append({"question_id": q.id, "code": q.code, "text": q.text, "answer": value})

    reply_matches = {
        qid: ("answered", value, quote)
        for qid, (value, quote) in (orch_state.clarification_plan or {}).get("reply_matches", {}).items()
    }
    reply_matches.update(reply_decisions)
    stage_q_matches = {
        **diag.get("question_updates", {}),
        **diag.get("flagged_question_matches", {}),
        **reply_matches,
    }
    for q in open_questions:
        if q is target_question:
            quote = target_answer.strip()
            record_answer(q, quote, quote)
            decision = stage_q_matches.get(q.id)
            linked = db.get(Requirement, q.requirement_id) if q.requirement_id else None
            if ((decision and decision[0] == "declined" and validate_quote(text, decision[2]).ok)
                    or _matching_exclusion(q, linked, ex.findings)
                    or re.fullmatch(r"(?:no|none|not needed|not required)[.!]?", quote, re.I)
                    or any(f.category == "excluded" and (f.field == q.field
                           or q.field == "admin_scope" and _same_feature(f.title, "Admin dashboard"))
                           for f in ex.findings)):
                exclusion_answers.add(q.id)
            continue
        if q.field != "payment_gateway" or not provider_pending:
            match = _answer_for(
                q, ex, text, currency_code=project.currency,
                use_rule_matching=(not reply_ai_authoritative and not ai_authoritative),
            )
            if match:
                record_answer(q, *match)
                continue
        linked = db.get(Requirement, q.requirement_id) if q.requirement_id else None
        excluded = _matching_exclusion(q, linked, ex.findings)
        if excluded:
            record_answer(q, excluded.quote, excluded.quote)
            exclusion_answers.add(q.id)
            continue
        if q.id in stage_q_matches and (
            reply_ai_authoritative
            or q.field not in {"payment_gateway", "admin_scope", "budget", "deadline", "order_payment_method"}
        ):
            status_tag, ans_val, ev_quote = stage_q_matches[q.id]
            evidence = validate_quote(text, ev_quote)
            if evidence.ok:
                intent_cat = scope_intent(text, evidence.start, evidence.end).category
                if status_tag == "declined" or intent_cat == "excluded":
                    record_answer(q, ans_val or ev_quote, ev_quote)
                    exclusion_answers.add(q.id)
                elif q.field in {"feature", "other", "scope_detail"} or intent_cat == "confirmed":
                    record_answer(q, ans_val, ev_quote)
                    continue
        if q.status == "open" and re.search(r"\benglish\s+only\b", text, re.I) and re.search(r"\b(?:translat\w*|language|bilingual|tamil)\b", q.text, re.I):
            record_answer(q, text[:220], text[:220])

    # A referenced estimate is not the amount the client authorized. Use the
    # exact ceiling clause ahead of a broad or conflicting model quotation.
    caps = currency.explicit_budget_caps(text, project.currency)
    cap_values = {value for value, _quote in caps}
    cap = caps[0] if len(cap_values) == 1 and None not in cap_values else None
    budget_answer = target_question is not None and (target_question.field == "budget" or bool(caps))
    budget_amount, budget_quote = cap or (ex.budget_paise, ex.budget_quote)
    if caps and not cap:
        budget_amount, budget_quote = None, ""
    if budget_answer and not caps and budget_amount is None and target_question.id not in exclusion_answers:
        quote = target_question.answer_quote
        if re.fullmatch(r"(?:[A-Za-z]{3}|[₹$€£])?\s*[0-9][0-9,]*(?:\.[0-9]+)?(?:\s*(?:thousand|million|lakh|lac|crore|k))?(?:\s+[A-Za-z]{3})?\s*[.!]?", quote, re.I):
            budget_amount, _ = currency.quoted_amount(quote, project.currency)
            budget_quote = quote

    # Keep the agreed amount until a different proposed budget is reviewed.
    conflicted_fields: set[str] = set()
    for detected in (orch_state.conflict_plan or {}).get("detected", []):
        field = detected.get("field")
        if not field or (field == "budget" and (caps or budget_answer)):
            continue
        conflicted_fields.add(field)
        conflicts.append(_open_conflict(
            db, project, response, field,
            detected.get("previous_value", ""), detected.get("new_value", ""),
            detected.get("previous_quote", ""), detected.get("new_quote", ""),
        ))
    previous_amount = project.client_budget_paise
    if budget_amount is not None and previous_amount is not None and previous_amount != budget_amount:
        if "budget" not in conflicted_fields:
            conflicted_fields.add("budget")
            conflicts.append(_open_conflict(
                db, project, response, "budget", currency.format_amount(previous_amount, project.currency),
                currency.format_amount(budget_amount, project.currency), _budget_quote(db, project), budget_quote,
            ))
    if budget_amount is not None and "budget" not in conflicted_fields:
        if previous_amount is None or cap or budget_answer:
            _apply_answer(db, project, "budget", currency.format_amount(budget_amount, project.currency),
                          budget_quote, response.id)

    if provider_pending:
        conflicted_fields.add("payment_gateway")

    # Answers become working requirements, except where a contradiction is
    # still open: those keep the previous fact until the user resolves it.
    for q in open_questions:
        if (q.status == "answered" and q.field != "budget" and q.field not in conflicted_fields and q.answer
                and q.id not in exclusion_answers
                and (q.field not in {"order_payment_method", "payment_gateway"} or (
                    q.field == "payment_gateway" and ex.payment_provider
                ))):
            value, quote = q.answer, q.answer_quote
            if q.field == "payment_gateway":
                value, quote = ex.payment_provider, ex.payment_quote
            _apply_answer(db, project, q.field, value, quote, response.id)

    untyped_target = target_question is not None and target_question.field in {"general", "other", "scope_detail"}
    answered_fact_fields = {q.field for q in open_questions if q.status == "answered"}
    applied_finding_fields: set[str] = set()
    for finding in ex.findings:
        if finding.category != "confirmed":
            continue
        if finding.field == "scope_detail":
            if not db.scalar(select(Requirement.id).where(
                Requirement.project_id == project.id, Requirement.field == finding.field,
                Requirement.category == "confirmed", Requirement.status == "active",
                Requirement.quote == finding.quote,
            )):
                db.add(Requirement(
                    project_id=project.id, response_id=response.id, field=finding.field,
                    title=finding.title, value=finding.value, category="confirmed", quote=finding.quote,
                    quote_start=finding.start, quote_end=finding.end, explanation=finding.explanation,
                    origin=finding.origin, confidence=finding.confidence,
                ))
        elif finding.field == "order_payment_method" or (
            ai_authoritative and (finding.field in {"hosting", "content_ownership"}
                                  or untyped_target and finding.field in ANSWER_FIELDS - {"budget", "payment_gateway"})
            and finding.field not in answered_fact_fields | conflicted_fields | applied_finding_fields
        ) or (
            finding.field == "payment_gateway" and not current_provider and not provider_pending
            and not any(q.field == "payment_gateway" and q.status == "answered" for q in open_questions)
        ):
            _apply_answer(db, project, finding.field, finding.value, finding.quote, response.id)
            applied_finding_fields.add(finding.field)

    resolved_now = {item["question_id"] for item in answered}
    answered_fields_now = {q.field for q in open_questions if q.id in resolved_now}
    known_uncertainties = set(db.execute(select(Requirement.field, Requirement.title, Requirement.quote).where(
        Requirement.project_id == project.id, Requirement.category.in_(["unclear", "excluded"]),
        Requirement.status == "active",
    )).tuples())
    for finding in ex.findings:
        key = (finding.field, finding.title, finding.quote)
        scope_finding = finding.intent and finding.category != "confirmed"
        if (not scope_finding and finding.origin != extraction_service.REVIEWED_UNCLEAR) or key in known_uncertainties:
            continue
        if finding.category == "unclear" and finding.field in (answered_fields_now - conflicted_fields):
            continue
        if finding.category == "excluded" and db.scalar(select(Requirement.id).where(
            Requirement.project_id == project.id, Requirement.field == finding.field,
            Requirement.title == finding.title, Requirement.category == "confirmed", Requirement.status == "active",
        )):
            continue  # Already agreed: the pending removal carries this evidence.
        if finding.category == "excluded" and finding.field == "payment_gateway" and current_provider and (
            _norm(current_provider.value) == _norm(finding.value)
        ):
            continue
        if finding.category == "excluded" or (finding.intent and finding.intent.action == "defer"):
            comparable_fields = {"feature", "scope_detail"} if finding.field in {"feature", "scope_detail"} else {finding.field}
            for previous in db.scalars(select(Requirement).where(
                Requirement.project_id == project.id, Requirement.field.in_(comparable_fields),
                Requirement.status == "active", Requirement.category == "unclear",
            )):
                same_item = _norm(previous.title) == _norm(finding.title) or (
                    finding.field in {"feature", "scope_detail"} and _same_feature(previous.title, finding.title)
                )
                if same_item:
                    previous.status = "superseded"
        explanation = (finding.explanation if finding.origin == extraction_service.REVIEWED_UNCLEAR or not scope_finding
                       else rules.describe_intent(finding.title, finding.intent))
        db.add(Requirement(
            project_id=project.id, response_id=response.id,
            field=finding.field, title=finding.title, value=finding.value, category=finding.category,
            quote=finding.quote, quote_start=finding.start, quote_end=finding.end,
            explanation=explanation, origin="scope_review" if scope_finding and finding.category == "unclear"
            and finding.origin not in {extraction_service.REVIEWED_UNCLEAR, extraction_service.REJECTED_UNCLEAR}
            else finding.origin, confidence=finding.confidence,
        ))
        known_uncertainties.add(key)

    # An explicit deliverable list is a clarification, not a scope proposal.
    declares_deliverables = bool(re.search(
        r"(deliverables?\s+(should|must|will)\s+(include|be)|should include|must include"
        r"|must have|required pages?|pages? (?:are|should be))", text, re.I))
    declared: set[str] = set()
    if declares_deliverables:
        for finding in ex.findings:
            if (finding.field != "feature" or finding.category != "confirmed"
                    or not re.search(r"\b(?:deliverables?[^.!?]*\binclude|must have|should include|required pages?)\b",
                                     finding.intent.quote if finding.intent else finding.quote, re.I)):
                continue
            key = _norm(finding.title)
            declared.add(key)
            exists = db.scalars(select(Requirement).where(
                Requirement.project_id == project.id,
                Requirement.field == "feature",
                Requirement.category == "confirmed",
            )).all()
            if not any(_norm(r.title) == key for r in exists):
                db.add(Requirement(
                    project_id=project.id, field="feature", title=finding.title,
                    value="Stated as a deliverable by the client", category="confirmed",
                    quote=finding.quote, quote_start=finding.start, quote_end=finding.end,
                    explanation="The client listed this explicitly as a deliverable.",
                    origin="rule", response_id=response.id,
                ))
            have = {_norm(d.text) for d in db.scalars(select(Deliverable).where(
                Deliverable.project_id == project.id)).all()}
            if key not in have:
                db.add(Deliverable(project_id=project.id, text=finding.title[:300], origin="confirmed"))
        db.flush()

    # ---- 3. scope changes ---------------------------------------------
    current = db.scalars(select(Requirement).where(
        Requirement.project_id == project.id,
        Requirement.field == "feature",
        Requirement.category == "confirmed", Requirement.status == "active",
    )).all()
    current_names = {_norm(r.title): r for r in current}
    current_ckeys = {
        extraction_service.canonical_key_for("feature", r.title): r for r in current
    }
    pending_rows = db.scalars(select(ScopeChange).where(
        ScopeChange.project_id == project.id,
        ScopeChange.decision.in_(["pending", "later"]),
    )).all()
    excluded_keys = {_norm(f.title) for f in ex.findings if f.field == "feature" and f.category == "excluded"}
    for change in pending_rows:
        if change.change_type == "add" and _norm(change.feature_name) in excluded_keys:
            change.decision, change.applied = "no", True
            change.decided_at = _now()
    pending = {_norm(c.feature_name) for c in pending_rows if not c.applied}

    for finding in ex.findings:
        if finding.field != "feature" or not finding.quote:
            continue
        key = _norm(finding.title)
        ckey = finding.canonical_key or extraction_service.canonical_key_for("feature", finding.title)
        agreed = current_names.get(key) or current_ckeys.get(ckey)
        if key in declared:
            continue
        # Anaphoric reference to an already-scoped website ("the website") is not a second site.
        is_existing_site_ref = (
            ckey == "feature:website"
            and any(k.startswith("feature:website") for k in current_ckeys)
            and not re.search(r"\b(?:second|separate|another|additional|new)\s+(?:web)?site\b", text, re.I)
        )
        if (finding.category == "confirmed" and not agreed and not is_existing_site_ref and key not in pending
                and not (provider_pending and finding.title == "Online payments")):
            impact, _reason = _impact(db, project, finding.title)
            change = ScopeChange(
                project_id=project.id, response_id=response.id,
                feature_name=finding.title, change_type="add",
                previous_scope="Not in the agreed scope",
                proposed_scope="Add to the agreed scope",
                description=f"The client asked for {finding.title.lower()} in this message.",
                quote=finding.quote, price_impact_paise=impact,
            )
            db.add(change)
            changes.append({"feature": finding.title, "type": "add"})
            pending.add(key)
            # Link/resolve any open conditional question for this exact feature so it isn't re-asked.
            for q in open_questions:
                if q.status == "open" and q.field == "feature" and (
                    _norm(finding.title) in _norm(q.text)
                    or extraction_service.canonical_key_for("feature", q.text) == ckey
                ):
                    q.status = "answered"
                    q.answer = f"Proposed scope addition ({finding.title}) — pending your Yes/No decision"
                    q.answer_quote = finding.quote
                    q.answer_response_id = response.id
                    q.answered_at = _now()
                    answered.append({"question_id": q.id, "code": q.code, "text": q.text, "answer": q.answer})
        # Moving an already agreed capability to a future phase is a proposed
        # scope modification; the current scope stays intact until approved.
        if finding.intent and finding.intent.action == "defer" and agreed and key not in pending:
            change = ScopeChange(project_id=project.id, response_id=response.id,
                feature_name=finding.title, change_type="modify",
                previous_scope="Included in the agreed scope", proposed_scope="Defer to a future phase",
                description="The client proposed deferring an agreed capability.", quote=finding.quote,
                price_impact_paise=-_impact(db, project, finding.title)[0])
            db.add(change)
            changes.append({"feature": finding.title, "type": "modify"})
            pending.add(key)
        if finding.category == "excluded" and agreed and key not in pending:
            if provider_pending and finding.title == "Online payments" and re.search(
                r"\b(?:instead of|replace|switch)\b", finding.quote, re.I,
            ):
                continue
            req = agreed
            change = ScopeChange(
                project_id=project.id, response_id=response.id,
                feature_name=req.title, change_type="remove",
                previous_scope=f"In scope: {req.title}",
                proposed_scope="Remove from the agreed scope",
                description=f"The client asked to remove {req.title.lower()}.",
                quote=finding.quote,
                price_impact_paise=-_impact(db, project, req.title)[0],
            )
            db.add(change)
            changes.append({"feature": req.title, "type": "remove"})
            pending.add(key)

    # ---- 4. new questions from genuinely new uncertainty --------------
    new_qs = []
    existing_questions = db.scalars(select(Question).where(Question.project_id == project.id)).all()
    known = {_norm(q.text) for q in existing_questions}
    known_fields = {q.field for q in existing_questions}
    uncertain_fields = {f.field for f in ex.findings if f.category == "unclear"}
    code_no = db.scalar(select(func.count(Question.id)).where(Question.project_id == project.id)) or 0
    answered_fields_now = {q.field for q in open_questions if q.status == "answered"}
    active_confirmed_fields = {r.field for r in db.scalars(select(Requirement).where(
        Requirement.project_id == project.id, Requirement.status == "active", Requirement.category == "confirmed")).all()}
    reply_candidates: list[dict] = []
    generated = (orch_state.clarification_plan or {}).get("reply_questions")
    if generated is None:
        generated = question_service.generate(ex, text)
    for spec in generated:
        if spec["field"] in answered_fields_now:
            continue
        if spec["field"] in active_confirmed_fields and spec["field"] not in uncertain_fields:
            continue
        if spec["field"] != "feature" and any(q.field == spec["field"] and q.status == "open" for q in existing_questions):
            continue
        if _norm(spec["text"]) in known:
            continue
        if spec["field"] in known_fields and spec["field"] not in uncertain_fields:
            continue
        reply_candidates.append(spec)
    for spec in reply_candidates:
        if _norm(spec["text"]) in known:
            continue
        code_no += 1
        q = Question(
            project_id=project.id, code=f"Q{code_no}", text=spec["text"],
            field=spec["field"], priority=spec["priority"], origin="hybrid",
        )
        db.add(q)
        new_qs.append(spec["text"])
        known.add(_norm(spec["text"]))

    response.summary = _summarise(budget_amount, answered, conflicts, changes)
    budget_metadata = {"budget_answer": {
        "status": "review" if "budget" in conflicted_fields else "applied" if budget_amount is not None else "unconfirmed",
        "amount": currency.format_amount(budget_amount, project.currency) if budget_amount is not None else "",
        "quote": budget_quote,
        "question_id": target_question.id,
    }} if budget_answer else {}
    response.analysis_json = json.dumps({
        **(source_metadata or {}), **budget_metadata,
        "answered": answered, "new_questions": new_qs,
        "scope_intents": [
            {"item": f.title, "field": f.field, "intent": f.intent.action, "quote": f.intent.quote,
             "phase": f.intent.phase, "condition": f.intent.condition}
            for f in ex.findings if f.intent and f.field in {"feature", "payment_gateway"}
        ],
    }, ensure_ascii=False)
    if progress_cb:
        progress_cb("finalizing", "Updating project brief and scope…")
    db.flush()
    ensure_pricing(db, project, commit=False)
    project.status = "clarifying"
    project.analysis_state = "done"
    db.commit()

    _strip_bilingual_if_english_only(db, project, text)
    if not defer_brief:
        refresh_brief(db, project, progress_cb=progress_cb)
    return {
        "response_id": response.id,
        "seq": response.seq,
        "answered": answered,
        "conflicts": conflicts,
        "scope_changes": changes,
        "new_questions": new_qs,
    }


PROVIDER_SCOPE_PREFIX = "Payment provider: "


def _propose_provider_change(db: Session, project: Project, response: ClientResponse, ex,
                             current: Requirement | None) -> dict | None:
    if not current:
        return None
    replacement = bool(ex.payment_provider and _norm(ex.payment_provider) != _norm(current.value))
    outgoing = next((f for f in ex.findings if f.field == "payment_gateway" and f.intent
                     and f.intent.action in {"exclude", "defer"} and _norm(f.value) == _norm(current.value)), None)
    if not replacement and not outgoing:
        return None
    previous = PROVIDER_SCOPE_PREFIX + current.value
    kind = "modify" if replacement else "remove"
    proposed = ("Use " + ex.payment_provider if replacement else
                "Defer to a future phase" if outgoing.intent.action == "defer" else "Remove from the agreed scope")
    quote = ex.payment_quote if replacement else outgoing.quote
    pending = db.scalars(select(ScopeChange).where(
        ScopeChange.project_id == project.id, ScopeChange.previous_scope == previous,
        ScopeChange.decision.in_(["pending", "later"]),
    )).all()
    for item in pending:
        if item.proposed_scope == proposed:
            return {"feature": current.value, "type": kind}
        item.decision, item.applied, item.decided_at = "no", True, _now()
    db.add(ScopeChange(
        project_id=project.id, response_id=response.id, feature_name=current.value,
        change_type=kind, previous_scope=previous, proposed_scope=proposed,
        description=f"{previous}. Proposed decision: {proposed}.", quote=quote,
        price_impact_paise=0,
    ))
    return {"feature": current.value, "type": kind}


def _budget_quote(db: Session, project: Project) -> str:
    row = db.scalars(select(Requirement).where(
        Requirement.project_id == project.id,
        Requirement.field == "budget",
        Requirement.category.in_(["confirmed", "unclear"]),
    )).first()
    return row.quote if row else ""


def _open_conflict(db, project, response, field, prev, new, prev_q, new_q) -> dict:
    existing = db.scalars(select(Conflict).where(
        Conflict.project_id == project.id, Conflict.field == field, Conflict.status == "open"
    )).first()
    if existing:
        existing.new_value = new
        existing.new_quote = new_q
        existing.response_id = response.id
        return {"id": existing.id, "field": field, "previous": existing.previous_value, "new": new}
    c = Conflict(
        project_id=project.id, response_id=response.id, field=field,
        previous_value=prev, new_value=new, previous_quote=prev_q, new_quote=new_q,
    )
    db.add(c)
    db.flush()
    return {"id": c.id, "field": field, "previous": prev, "new": new}


def _impact(db: Session, project: Project, name: str) -> tuple[int, str]:
    row = _find_pricing(db, project.id, name)
    if row:
        return row.price_paise, "price from your current estimate"
    ckey = extraction_service.canonical_key_for("feature", name)
    price, reason = pricing_service.project_hint(project, name, canonical_key=ckey)
    return price, reason


def _summarise(budget_amount, answered, conflicts, changes) -> str:
    bits = []
    if answered:
        bits.append(f"{len(answered)} question{'s' if len(answered) != 1 else ''} answered")
    if changes:
        bits.append(f"{len(changes)} scope change{'s' if len(changes) != 1 else ''} proposed")
    if conflicts:
        bits.append(f"{len(conflicts)} conflict{'s' if len(conflicts) != 1 else ''} to resolve")
    if budget_amount is not None and not any(item["field"] == "budget" for item in conflicts):
        bits.append("budget updated")
    if not bits:
        bits.append("No answers or scope changes detected")
    return "; ".join(bits).capitalize()


# ---------------------------------------------------------------------------
# conflict resolution
# ---------------------------------------------------------------------------

def resolve_conflict(db: Session, conflict: Conflict, choice: str, *, defer_brief: bool = False) -> Conflict:
    project = db.get(Project, conflict.project_id)
    if conflict.status != "open":
        raise ValueError("This conflict has already been resolved.")

    if choice == "keep_previous":
        conflict.resolution = "keep_previous"
        conflict.resolved_value = conflict.previous_value
        conflict.status = "resolved"
    elif choice in {"accept_new", "new"}:
        conflict.resolution = "accept_new"
        conflict.resolved_value = conflict.new_value
        conflict.status = "resolved"
        _apply_fact(db, project, conflict.field, conflict.new_value, conflict.new_quote, conflict.response_id)
    elif choice in {"keep_open", "later"}:
        raise ValueError("Leaving the conflict open is already the current state.")
    else:
        raise ValueError("Unknown resolution.")

    if conflict.field == "budget" and conflict.response_id:
        response = db.get(ClientResponse, conflict.response_id)
        metadata = json.loads(response.analysis_json or "{}") if response else {}
        if metadata.get("budget_answer", {}).get("status") == "review":
            metadata["budget_answer"]["status"] = "applied" if conflict.resolution == "accept_new" else "kept"
            response.analysis_json = json.dumps(metadata, ensure_ascii=False)

    # The visible checklist must agree with the user's conflict decision.
    for q in db.scalars(select(Question).where(Question.project_id == project.id, Question.field == conflict.field)).all():
        q.status = "answered"
        q.answer = conflict.resolved_value
        q.answer_quote = conflict.new_quote if choice in {"accept_new", "new"} else conflict.previous_quote
        q.answer_response_id = conflict.response_id if choice in {"accept_new", "new"} else None
        q.answered_at = _now()
    conflict.resolved_at = _now()
    db.commit()
    if not defer_brief:
        refresh_brief(db, project)
    return conflict


def _apply_fact(db: Session, project: Project, field: str, value: str, quote: str, response_id: str | None):
    """Apply a resolved conflict, reusing the answer pipeline for requirements."""
    if field == "budget":
        digits = re.sub(r"[^\d]", "", value)
        if digits:
            from decimal import Decimal
            amount = re.search(r"[0-9][0-9,]*(?:\.[0-9]+)?", value)
            project.client_budget_paise = currency.minor(Decimal(amount.group().replace(",", "")), project.currency)
            project.budget_source = "client"
    _apply_answer(db, project, field, value, quote or "", response_id or "")


# ---------------------------------------------------------------------------
# scope decisions
# ---------------------------------------------------------------------------

def decide_scope_change(db: Session, change: ScopeChange, decision: str, *, commit: bool = True) -> ScopeChange:
    project = db.get(Project, change.project_id)
    if change.decision != "pending" and change.applied:
        raise ValueError("This change has already been decided.")

    if decision == "yes":
        if not change.applied:
            before = sum(r.price_paise for r in project.pricing if r.included)
            _apply_change(db, project, change)
            db.flush()
            db.expire(project, ["pricing"])
            after = sum(r.price_paise for r in project.pricing if r.included)
            change.applied_cost_delta = after - before
        change.decision = "yes"
        change.applied = True
    elif decision == "no":
        change.decision = "no"
        change.applied = True
    elif decision == "later":
        change.decision = "later"
        change.applied = False
    else:
        raise ValueError("Decision must be yes, no or later.")

    if decision == "yes":
        for q in db.scalars(select(Question).where(Question.project_id == project.id, Question.field == "feature", Question.status == "open")).all():
            if _norm(change.feature_name) in _norm(q.text):
                q.status = "answered"
                q.answer = change.proposed_scope
                q.answer_quote = change.quote
                q.answer_response_id = change.response_id
                q.answered_at = _now()
    change.decided_at = _now()
    project.status = "clarifying"
    if commit:
        db.commit()
        refresh_brief(db, project)
    else:
        db.flush()
    return change


def _apply_change(db: Session, project: Project, change: ScopeChange):
    if change.previous_scope.startswith(PROVIDER_SCOPE_PREFIX):
        current = db.scalars(select(Requirement).where(
            Requirement.project_id == project.id, Requirement.field == "payment_gateway",
            Requirement.category == "confirmed", Requirement.status == "active",
        )).first()
        if not current or current.value != change.previous_scope.removeprefix(PROVIDER_SCOPE_PREFIX):
            raise ValueError("The agreed payment provider changed. Review the latest scope before applying this proposal.")
        if change.change_type == "modify":
            _apply_answer(db, project, "payment_gateway", change.proposed_scope.removeprefix("Use "),
                          change.quote, change.response_id)
        else:
            current.status = "superseded"
            response = db.get(ClientResponse, change.response_id) if change.response_id else None
            start = response.text.find(change.quote) if response else -1
            db.add(Requirement(
                project_id=project.id, field="payment_gateway", title=current.value,
                value=current.value, category="excluded", quote=change.quote, quote_start=start,
                quote_end=start + len(change.quote) if start >= 0 else -1,
                response_id=change.response_id, origin="manual",
                explanation="Provider removal approved for this scope.",
            ))
        return
    key = _norm(change.feature_name)
    req = db.scalars(select(Requirement).where(
        Requirement.project_id == project.id, Requirement.field == "feature",
    )).all()
    match = next((r for r in req if _norm(r.title) == key and r.status == "active"), None)

    if change.change_type == "add":
        # An earlier tentative/excluded finding does not count as an accepted
        # feature. Keep its evidence, supersede it and add a source-linked fact.
        active_matches = [r for r in req if _norm(r.title) == key and r.status == "active"]
        if not any(r.category == "confirmed" for r in active_matches):
            for previous in active_matches:
                previous.status = "superseded"
            response = db.get(ClientResponse, change.response_id) if change.response_id else None
            start = response.text.find(change.quote) if response and change.quote else -1
            db.add(Requirement(
                project_id=project.id, field="feature", title=change.feature_name,
                value="Accepted into scope", category="confirmed",
                quote=change.quote, quote_start=start,
                quote_end=start + len(change.quote) if start >= 0 else -1,
                explanation="Scope change approved by the user.",
                origin="manual", response_id=change.response_id,
            ))
        existing = next((d for d in db.scalars(select(Deliverable).where(
            Deliverable.project_id == project.id)).all() if _norm(d.text) == key), None)
        if not existing:
            db.add(Deliverable(project_id=project.id, text=change.feature_name, origin="confirmed"))
        _ensure_pricing_row(db, project, change.feature_name)

    elif change.change_type == "remove":
        if match:
            match.status = "superseded"
            response = db.get(ClientResponse, change.response_id) if change.response_id else None
            start = response.text.find(change.quote) if response else -1
            db.add(Requirement(
                project_id=project.id, field="feature", title=match.title,
                value="Removed by approved scope change", category="excluded", quote=change.quote,
                quote_start=start, quote_end=start + len(change.quote) if start >= 0 else -1,
                response_id=change.response_id, origin="manual",
                explanation="Scope removal approved by the user.",
            ))
        price_row = _find_pricing(db, project.id, change.feature_name)
        if price_row:
            price_row.archived = True
            price_row.included = False
            price_row.essential = False
        for d in db.scalars(select(Deliverable).where(Deliverable.project_id == project.id)).all():
            if _norm(d.text) == key:
                db.delete(d)
        field = FEATURE_QUESTION_FIELDS.get(key)
        if field:
            for q in db.scalars(select(Question).where(
                Question.project_id == project.id,
                Question.field == field,
                Question.status == "open",
            )).all():
                q.dismissed = True

    elif change.change_type == "modify" and match:
        if change.proposed_scope == "Defer to a future phase":
            match.status = "superseded"
            response = db.get(ClientResponse, change.response_id) if change.response_id else None
            start = response.text.find(change.quote) if response and change.quote else -1
            db.add(Requirement(project_id=project.id, field="feature", title=change.feature_name,
                category="unclear", value=change.proposed_scope, quote=change.quote,
                quote_start=start, quote_end=start+len(change.quote) if start >= 0 else -1,
                response_id=change.response_id, origin="manual",
                explanation="Deferral approved by the user; not in the current agreed deliverables."))
            price_row = _find_pricing(db, project.id, change.feature_name)
            if price_row:
                price_row.archived = True
                price_row.essential = False
                price_row.included = False
            for d in db.scalars(select(Deliverable).where(Deliverable.project_id == project.id)).all():
                if _norm(d.text) == key:
                    d.origin = "proposed"
        else:
            match.value = change.proposed_scope


def _ensure_pricing_row(db: Session, project: Project, name: str) -> PricingFeature:
    existing = _find_pricing(db, project.id, name)
    if existing:
        if existing.archived:
            existing.archived = False
            existing.included = True
            existing.essential = not pricing_service.is_optional(name)
        return existing
    ckey = extraction_service.canonical_key_for("feature", name)
    price, reason = pricing_service.project_hint(project, name, canonical_key=ckey)
    row = PricingFeature(
        project_id=project.id, name=name[:200], description=f"Estimated work for {name.lower()}.",
        reason=reason, price_paise=price,
        essential=not pricing_service.is_optional(name, canonical_key=ckey),
        priority=pricing_service.default_priority(name, canonical_key=ckey),
        included=True, origin="estimate",
    )
    db.add(row)
    return row


def _same_pricing_target(a: str, b: str) -> bool:
    na, nb = _norm(a), _norm(b)
    if na == nb:
        return True
    ca = extraction_service.canonical_key_for("feature", a)
    cb = extraction_service.canonical_key_for("feature", b)
    if ca != cb:
        return False
    if ca == "feature:website":
        return na == "website" or nb == "website"
    return True


def ensure_pricing(
    db: Session,
    project: Project,
    pricing_plan: dict[str, dict] | None = None,
    *, commit: bool = True,
) -> list[PricingFeature]:
    """Create initial estimate rows for confirmed features (never overwrite).

    ``pricing_plan`` is the BudgetIntelligenceAgent's validated deterministic
    output. When a feature is missing from the plan the same rate helper runs
    as a safe fallback, so persisted values are always integer paise.
    """
    existing = db.scalars(select(PricingFeature).where(PricingFeature.project_id == project.id)).all()
    existing_names = [p.name for p in existing]
    confirmed = db.scalars(select(Requirement).where(
        Requirement.project_id == project.id,
        Requirement.field == "feature",
        Requirement.category == "confirmed",
        Requirement.status == "active",
    )).all()
    plan = pricing_plan or {}
    for req in confirmed:
        if any(_same_pricing_target(req.title, en) for en in existing_names):
            continue
        planned = plan.get(req.title)
        if planned and project.currency == "INR":
            price = int(planned["price_paise"])
            reason = planned.get("reason", "deterministic rate hint")
            essential = bool(planned.get("essential", True))
            priority = int(planned.get("priority", 3))
        else:
            ckey = extraction_service.canonical_key_for("feature", req.title)
            price, reason = pricing_service.project_hint(project, req.title, canonical_key=ckey)
            essential = not pricing_service.is_optional(req.title, canonical_key=ckey)
            priority = pricing_service.default_priority(req.title, canonical_key=ckey)
        db.add(PricingFeature(
            project_id=project.id, name=req.title[:200],
            description=f"Estimated work for {req.title.lower()}.",
            reason=reason, price_paise=price,
            essential=essential, priority=priority,
            included=True, origin="estimate", requirement_id=req.id,
        ))
        existing_names.append(req.title)
    if confirmed:
        project.status = "priced" if project.status in {"analyzed", "clarifying"} else project.status
    if commit:
        db.commit()
    else:
        db.flush()
    return db.scalars(select(PricingFeature).where(PricingFeature.project_id == project.id)).all()


def pricing_totals(project: Project, rows: list[PricingFeature]) -> dict:
    rows = [row for row in rows if not row.archived]
    essential = sum(r.price_paise for r in rows if r.essential)
    optional = sum(r.price_paise for r in rows if not r.essential)
    included = sum(r.price_paise for r in rows if r.included)
    budget = project.client_budget_paise
    return {
        "essential_paise": essential,
        "optional_paise": optional,
        "total_paise": included,
        "all_features_paise": essential + optional,
        "budget_paise": budget,
        "remaining_paise": (budget - included) if budget is not None else None,
        "over_budget_paise": max(0, included - budget) if budget is not None else None,
    }


# ---------------------------------------------------------------------------
# brief
# ---------------------------------------------------------------------------

def working_brief(db: Session, project: Project) -> BriefVersion:
    row = db.scalars(select(BriefVersion).where(
        BriefVersion.project_id == project.id, BriefVersion.status == "draft"
    ).order_by(BriefVersion.version_no.desc())).first()
    if row:
        return row
    version_no = (db.scalar(select(func.max(BriefVersion.version_no)).where(
        BriefVersion.project_id == project.id)) or 0) + 1
    row = BriefVersion(project_id=project.id, version_no=max(1, version_no), status="draft",
                       content="{}", edited_fields="[]")
    db.add(row)
    db.commit()
    return row


def compose_brief(db: Session, project: Project) -> dict:
    reqs = db.scalars(select(Requirement).where(
        Requirement.project_id == project.id, Requirement.status == "active"
    ).order_by(Requirement.created_at)).all()
    rows = db.scalars(select(PricingFeature).where(
        PricingFeature.project_id == project.id, PricingFeature.archived.is_(False))).all()
    deliverables = db.scalars(select(Deliverable).where(
        Deliverable.project_id == project.id)).all()
    pending = db.scalars(select(ScopeChange).where(
        ScopeChange.project_id == project.id, ScopeChange.decision.in_(["pending", "later"]))).all()

    def by(field: str, category: str = "confirmed"):
        return [r for r in reqs if r.field == field and r.category == category and r.status == "active"]

    budget = project.client_budget_paise
    budget_conflict = db.scalars(select(Conflict).where(
        Conflict.project_id == project.id, Conflict.field == "budget", Conflict.status == "open",
    )).first()
    deadline = by("deadline")
    content = by("content_ownership")
    hosting = by("hosting")
    acceptance = by("acceptance_criteria")
    dod = by("definition_of_done")

    confirmed_features = [r for r in reqs if r.field == "feature" and r.category == "confirmed"]
    unclear = [r for r in reqs if r.category == "unclear"]
    missing = [r for r in reqs if r.category == "missing"]
    excluded = [r for r in reqs if r.category == "excluded"]

    # One decision per field, even when several vague words point at it.
    unresolved: list[Requirement] = []
    unresolved_fields: set[str] = set()
    for r in unclear + missing:
        decision_key = r.field + (":" + r.title if r.field == "feature" else "")
        if decision_key in unresolved_fields:
            continue
        unresolved_fields.add(decision_key)
        unresolved.append(r)

    questions = db.scalars(
        select(Question).where(
            Question.project_id == project.id, Question.status == "open", Question.dismissed.is_(False),
        ).order_by(Question.priority.desc(), Question.created_at, Question.id)
    ).all()

    overview = ""
    if confirmed_features:
        overview = "Build " + ", ".join(f.title.lower() for f in confirmed_features[:6])
        if deadline:
            overview += f", to be delivered {deadline[0].value}"
        overview += "."

    return {
        "title": project.name,
        "client": project.client_name or "To be confirmed",
        "overview": overview or "To be confirmed",
        "objectives": [f.title for f in confirmed_features][:10],
        "confirmed_requirements": [
            {"title": r.title, "value": currency.format_amount(budget, project.currency)
             if r.field == "budget" and budget is not None else r.value, "evidence": r.quote}
            for r in reqs if r.category == "confirmed" and r.field != "feature"
        ],
        "features": [{"title": f.title, "evidence": f.quote} for f in confirmed_features],
        "deliverables": [{"text": d.text, "origin": d.origin, "done": d.done} for d in deliverables],
        "constraints": [
            {"title": r.title, "value": r.value} for r in reqs
            if r.category == "confirmed" and r.field in {"technical", "security_requirements", "performance_target", "integrations"}
        ],
        "technical_requirements": [
            {"title": r.title, "value": r.value} for r in reqs
            if r.category == "confirmed" and r.field in {"technical", "integrations", "performance_target"}
        ],
        "responsibilities": [
            {"title": "Hosting and domain", "value": hosting[0].value if hosting else "To be confirmed"},
            {"title": "Content and assets", "value": content[0].value if content else "To be confirmed"},
        ],
        "hosting": hosting[0].value if hosting else "To be confirmed",
        "content_ownership": content[0].value if content else "To be confirmed",
        "budget": currency.format_amount(budget, project.currency) if budget is not None else "To be confirmed",
        "budget_conflict": {"previous": budget_conflict.previous_value, "proposed": budget_conflict.new_value}
        if budget_conflict else None,
        "deadline": deadline[0].value if deadline else "To be confirmed",
        "acceptance_criteria": acceptance[0].value if acceptance else "To be confirmed",
        "definition_of_done": dod[0].value if dod else "To be confirmed",
        "outstanding_decisions": [r.title for r in unresolved],
        "open_requirements": [
            {"title": r.title, "field": r.field, "value": r.value,
             "category": r.category, "explanation": r.explanation, "origin": r.origin, "quote": r.quote}
            for r in unclear + missing
        ],
        "client_questions": [q.text for q in questions],
        "out_of_scope": [r.title for r in excluded],
        "proposed_scope": [
            {"feature": c.feature_name, "type": c.change_type,
             "detail": c.proposed_scope if c.previous_scope.startswith(PROVIDER_SCOPE_PREFIX) else "",
             "price_impact": currency.format_amount(c.price_impact_paise, project.currency) if c.price_impact_paise else ""}
            for c in pending
        ],
        "estimate": {
            "total": currency.format_amount(sum(r.price_paise for r in rows if r.included), project.currency) if rows else "To be confirmed",
            "essential": currency.format_amount(sum(r.price_paise for r in rows if r.essential), project.currency) if rows else "To be confirmed",
            "optional": currency.format_amount(sum(r.price_paise for r in rows if not r.essential), project.currency) if rows else "To be confirmed",
        },
        "status": project.status,
    }


def brief_fingerprints(project: Project, facts: dict) -> dict:
    from app.services import brief_document
    hashes = {key: brief_document.fingerprint(value) for key, value in facts.items()}
    hashes['validated_evidence'] = brief_document.fingerprint(sorted(
        (r.id, r.category, r.field, r.title, r.value, r.quote)
        for r in project.requirements if r.status == 'active'))
    return hashes


def generation_facts(db: Session, project: Project, facts: dict) -> dict:
    """Facts safe to turn into a client-visible brief.

    Internal estimates, price-impact metadata, private question text and
    evidence hashes never belong in the document every client can read.
    """
    public = {key: value for key, value in facts.items()
              if key not in {"estimate", "document_fact_hashes"}}
    shared = db.scalars(select(Question).where(
        Question.project_id == project.id, Question.status == "open",
        Question.dismissed.is_(False), Question.shared.is_(True),
    )).all()
    public["client_questions"] = [row.text for row in shared]
    public["proposed_scope"] = [
        {key: item.get(key, "") for key in ("feature", "type", "detail")}
        if isinstance(item, dict) else item
        for item in public.get("proposed_scope", [])
    ]
    return public


def _commit_brief(db: Session, project: Project, row: BriefVersion, actor=None):
    from app.services import live_brief
    live_brief.sync_shared_revision(db, project, draft=row, actor=actor)
    db.commit()


def refresh_brief(db: Session, project: Project, force: bool = False,
                  progress_cb: Callable[[str, str], None] | None = None) -> BriefVersion:
    row = working_brief(db, project)
    from app.services import ai, brief_document
    from app.config import settings
    from app.agents.base import AgentIntent
    from app.agents.orchestrator import orchestrator

    original_content = row.content
    original_fields = row.edited_fields
    edited = json.loads(original_fields or "[]")
    previous = row.sections
    facts = compose_brief(db, project)
    hashes = brief_fingerprints(project, facts)
    old_hashes = previous.get("document_fact_hashes", {})
    changed = [key for key, digest in hashes.items() if old_hashes.get(key) != digest]
    if not project.snapshots and not project.responses and not any(r.status == "active" for r in project.requirements):
        # A newly created empty workspace has no client evidence to synthesize.
        # Metadata edits must not launch speculative AI briefs.
        if not edited:
            row.content = json.dumps(facts, ensure_ascii=False)
        _commit_brief(db, project, row)
        return row
    if not changed and previous.get("generated_document"):
        if row.stale and not edited:
            row.stale = False
            _commit_brief(db, project, row)
        return row
    if (not force and not edited and previous.get("generated_document")
            and "budget_conflict" in changed
            and set(changed) <= {"budget_conflict", "status"}
            and (not previous.get("budget_conflict") or previous.get("budget_conflict_outside_document"))):
        # A pending-only budget proposal belongs in review. It does not change
        # the saved shared document or invalidate approval of the agreed scope.
        row.content = json.dumps({
            **previous, **facts, "document_fact_hashes": hashes,
            "budget_conflict_outside_document": bool(facts["budget_conflict"]),
        }, ensure_ascii=False)
        row.stale = False
        _commit_brief(db, project, row)
        return row
    if not force and previous.get("generated_document") and set(changed) <= {"title", "client", "status"}:
        document = brief_document.update_metadata(previous["generated_document"], previous, facts)
        rich, text = brief_document.render(document)
        generated = {**facts, "generated_document": document, "rich_document": rich,
                     "rich_document_text": text, "document_fact_hashes": hashes}
        row.content = json.dumps(
            {**previous, "suggested_document": generated} if edited else generated, ensure_ascii=False,
        )
        row.stale = bool(edited)
        _commit_brief(db, project, row)
        return row
    ai.require_ai()
    if ai.is_configured():
        requirements = db.scalars(select(Requirement).where(
            Requirement.project_id == project.id, Requirement.status == "active",
        )).all()
        request = project.snapshots[-1].text if project.snapshots else ""
        public_facts = generation_facts(db, project, facts)
        payload = {
            "original_request": request, "facts": public_facts,
            "requirements": [{"id": r.id, "title": r.title,
                              "value": facts["budget"] if r.field == "budget" and r.category == "confirmed" else r.value,
                              "category": r.category, "quote": r.quote} for r in requirements],
            "client_responses": [r.text for r in project.responses],
            "existing_document": previous.get("generated_document"),
            "existing_user_authored_brief": previous.get("rich_document_text", ""),
            "changed_fact_keys": changed,
            "authority_changed": "validated_evidence" in changed,
        }
        try:
            _, state = orchestrator.run(db, project, project.session_id, AgentIntent.REFRESH_BRIEF,
                                        metadata={"brief_document_input": payload}, progress_cb=progress_cb)
            document = state.brief_plan.get("document")
            if document:
                db.refresh(row, with_for_update=True)
                if row.content != original_content or row.edited_fields != original_fields:
                    db.commit()
                    return row
                db.expire_all()
                latest_facts = compose_brief(db, project)
                if latest_facts != facts:
                    row.stale = True
                    _commit_brief(db, project, row)
                    return row
                rich, text = brief_document.render(document)
                generated = {**facts, "generated_document": document, "rich_document": rich,
                             "rich_document_text": text, "document_fact_hashes": hashes}
                if edited:
                    row.content = json.dumps({**previous, "suggested_document": generated}, ensure_ascii=False)
                    row.stale = True
                else:
                    row.content = json.dumps(generated, ensure_ascii=False)
                    row.stale = False
                _commit_brief(db, project, row)
                return row
        except (ValueError, ai.AIUnavailable):
            if settings.ai_required:
                raise ai.AIUnavailable("AI brief generation could not complete.") from None
            # Keep the last document and mark it for review when generation is unavailable.
            if previous.get("rich_document"):
                row.stale = True
                _commit_brief(db, project, row)
                return row
            row.content = json.dumps(facts, ensure_ascii=False)
            row.stale = True
            _commit_brief(db, project, row)
            return row
    if edited:
        row.stale = True
        _commit_brief(db, project, row)
        return row
    row.content = json.dumps(facts, ensure_ascii=False)
    row.stale = False
    _commit_brief(db, project, row)
    return row


def approve_brief(db: Session, project: Project, note: str = "") -> BriefVersion:
    current = working_brief(db, project)
    facts = compose_brief(db, project)
    sections = {
        **facts,
        **current.sections,
        **{key: facts[key] for key in ("open_requirements", "client_questions", "deliverables")},
    }
    version_no = (db.scalar(select(func.max(BriefVersion.version_no)).where(
        BriefVersion.project_id == project.id)) or 0) + 1
    snapshot = BriefVersion(
        project_id=project.id,
        version_no=version_no,
        status="approved",
        content=json.dumps(sections, ensure_ascii=False),
        edited_fields=current.edited_fields,
        approval_note=note or "Approval recorded by the user.",
        approved_at=_now(),
    )
    db.add(snapshot)
    project.status = "approved"
    db.commit()
    return snapshot


# ---------------------------------------------------------------------------
# project stats
# ---------------------------------------------------------------------------

def project_stats(db: Session, project: Project) -> dict:
    confirmed = db.scalar(select(func.count(Requirement.id)).where(
        Requirement.project_id == project.id, Requirement.category == "confirmed",
        Requirement.status == "active")) or 0
    unresolved = db.scalar(select(func.count(Question.id)).where(
        Question.project_id == project.id, Question.status == "open", Question.dismissed.is_(False))) or 0
    answered = db.scalar(select(func.count(Question.id)).where(
        Question.project_id == project.id, Question.status == "answered")) or 0
    conflicts = db.scalar(select(func.count(Conflict.id)).where(
        Conflict.project_id == project.id, Conflict.status == "open")) or 0
    pending = db.scalar(select(func.count(ScopeChange.id)).where(
        ScopeChange.project_id == project.id, ScopeChange.decision.in_(["pending", "later"]))) or 0
    rows = db.scalars(select(PricingFeature).where(PricingFeature.project_id == project.id)).all()
    total = sum(r.price_paise for r in rows if r.included) if rows else None
    responses = db.scalar(select(func.count(ClientResponse.id)).where(
        ClientResponse.project_id == project.id)) or 0
    request_count = db.scalar(select(func.count(RequestSnapshot.id)).where(
        RequestSnapshot.project_id == project.id)) or 0
    approved = db.scalar(select(func.count(BriefVersion.id)).where(
        BriefVersion.project_id == project.id, BriefVersion.status == "approved")) or 0

    steps = [
        bool(request_count),
        project.analysis_state == "done",
        confirmed > 0,
        answered > 0,
        responses > 0,
        bool(rows),
        approved > 0,
    ]
    progress = round(sum(1 for s in steps if s) / len(steps) * 100)
    if project.plan_json and project.plan_json != "{}":
        from app.services.planning_evidence import active_tasks, confirmed_sources, progress as implementation_progress
        plan = json.loads(project.plan_json)
        plan["source_labels"] = confirmed_sources(db, project.id)
        progress = implementation_progress(active_tasks(plan))["percent"]

    return {
        "confirmed_count": confirmed,
        "unclear_count": db.scalar(select(func.count(Requirement.id)).where(Requirement.project_id == project.id, Requirement.category == "unclear", Requirement.status == "active")) or 0,
        "missing_count": db.scalar(select(func.count(Requirement.id)).where(Requirement.project_id == project.id, Requirement.category == "missing", Requirement.status == "active")) or 0,
        "unresolved_count": unresolved,
        "answered_count": answered,
        "conflicts_open": conflicts,
        "scope_pending": pending,
        "response_count": responses,
        "estimated_total_paise": total,
        "approved_versions": approved,
        "progress": progress,
    }
