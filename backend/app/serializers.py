"""JSON shapes returned by the API. Kept in one place so the frontend and the
tests agree on a single contract."""
from __future__ import annotations

import json
from datetime import timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    BriefVersion, ClientResponse, Conflict, Deliverable,
    PricingFeature, Project, Question, Requirement, ScopeChange,
)
from app.services import workspace
from app.services import currency


def iso(dt) -> str | None:
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat() if dt else None


def requirement(r: Requirement) -> dict:
    return {
        "id": r.id,
        "title": r.title,
        "field": r.field,
        "value": r.value,
        "category": r.category,
        "quote": r.quote,
        "quote_start": r.quote_start,
        "quote_end": r.quote_end,
        "explanation": r.explanation,
        "origin": r.origin,
        "confidence": r.confidence,
        "status": r.status,
        "source_id": r.response_id or r.snapshot_id,
        "source_kind": "response" if r.response_id else "request",
    }


def question(q: Question, answer_author: str = "") -> dict:
    return {
        "id": q.id,
        "requirement_id": q.requirement_id,
        "code": q.code,
        "text": q.text,
        "field": q.field,
        "priority": q.priority,
        "status": q.status,
        "answer": q.answer,
        "answer_quote": q.answer_quote,
        "answer_response_id": q.answer_response_id,
        "answered_at": iso(q.answered_at),
        "answer_author": answer_author,
        "dismissed": q.dismissed,
        "shared": bool(q.shared),
        "shared_with": q.shared_with,
    }


def pricing(p: PricingFeature, code: str = "INR") -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "description": p.description,
        "reason": p.reason,
        "price_paise": p.price_paise,
        "price_inr": float(currency.major(p.price_paise, code)),
        "essential": p.essential,
        "priority": p.priority,
        "included": p.included,
        "archived": p.archived,
        "origin": p.origin,
    }


def deliverable(d: Deliverable) -> dict:
    return {"id": d.id, "text": d.text, "origin": d.origin, "done": d.done}


def response(r: ClientResponse) -> dict:
    return {
        "id": r.id,
        "seq": r.seq,
        "text": r.text,
        "summary": r.summary,
        "analysis": json.loads(r.analysis_json or "{}"),
        "created_at": iso(r.created_at),
    }


def scope_change(c: ScopeChange, code: str = "INR") -> dict:
    return {
        "id": c.id,
        "feature_name": c.feature_name,
        "change_type": c.change_type,
        "previous_scope": c.previous_scope,
        "proposed_scope": c.proposed_scope,
        "description": c.description,
        "quote": c.quote,
        "price_impact_paise": c.price_impact_paise,
        "price_impact_label": (currency.format_amount(abs(c.price_impact_paise), code) if c.price_impact_paise else ""),
        "decision": c.decision,
        "applied": c.applied,
        "applied_cost_delta": c.applied_cost_delta,
        "response_id": c.response_id,
        "created_at": iso(c.created_at),
        "decided_at": iso(c.decided_at),
    }


def conflict(c: Conflict) -> dict:
    return {
        "id": c.id,
        "field": c.field,
        "previous_value": c.previous_value,
        "new_value": c.new_value,
        "previous_quote": c.previous_quote,
        "new_quote": c.new_quote,
        "status": c.status,
        "resolution": c.resolution,
        "resolved_value": c.resolved_value,
        "response_id": c.response_id,
        "created_at": iso(c.created_at),
    }


def brief_version(v: BriefVersion, full: bool = True) -> dict:
    data = {
        "id": v.id,
        "version_no": v.version_no,
        "status": v.status,
        "stale": v.stale,
        "approval_note": v.approval_note,
        "approved_at": iso(v.approved_at),
        "edited_fields": json.loads(v.edited_fields or "[]"),
        "created_at": iso(v.created_at),
        "updated_at": iso(v.updated_at),
    }
    if full:
        data["sections"] = v.sections
    return data


def project_summary(db: Session, p: Project) -> dict:
    stats = workspace.project_stats(db, p)
    latest_response = db.scalars(select(ClientResponse).where(ClientResponse.project_id == p.id).order_by(ClientResponse.seq.desc())).first()
    from sqlalchemy import func
    from app.collaboration_models import CollaborationReview, ProjectActivity, ProjectMember, SharedBrief
    from app.services import collaboration as collab
    pending = dict(db.execute(select(CollaborationReview.kind, func.count()).where(
        CollaborationReview.project_id == p.id, CollaborationReview.status.in_(("pending", "later")),
    ).group_by(CollaborationReview.kind)).all())
    recent = db.scalar(select(ProjectActivity.description).where(
        ProjectActivity.project_id == p.id,
        ProjectActivity.kind.notin_(collab.ROUTINE_ACTIVITY_KINDS),
    ).order_by(ProjectActivity.created_at.desc()).limit(1))
    from app.services import live_brief
    shared = live_brief.latest_shared(db, p.id)
    if p.brief_shared:
        live_brief.ensure_current(db, p)
        shared = live_brief.latest_shared(db, p.id)
    active = db.scalar(select(func.count()).select_from(ProjectMember).where(
        ProjectMember.project_id == p.id, ProjectMember.status == "active"))
    approvers = live_brief.approver_ids(db, p.id)
    approved = len({row.actor_id for row in db.scalars(select(CollaborationReview).where(
        CollaborationReview.project_id == p.id, CollaborationReview.kind == "approval",
        CollaborationReview.revision == shared.revision, CollaborationReview.status == "accepted",
    )).all() if row.actor_id in set(approvers)}) if shared else 0
    return {
        "latest_response": response(latest_response) if latest_response else None,
        "id": p.id,
        "name": p.name,
        "client_name": p.client_name,
        "currency": p.currency,
        "currency_digits": currency.digits(p.currency),
        "rate_per_inr": p.rate_per_inr,
        "status": p.status,
        "created_at": iso(p.created_at),
        "updated_at": iso(p.updated_at),
        "budget_paise": p.client_budget_paise,
        "collaboration": {"active_members": active, "pending_answers": pending.get("answer", 0),
                          "pending_scope": pending.get("scope", 0), "pending_briefs": max(0, len(approvers) - approved) if shared and p.brief_shared else 0,
                          "pending_reversals": 0, "latest_activity": recent},
        "stats": stats,
    }


def workspace_payload(db: Session, p: Project) -> dict:
    from app.services import suggestion_context, collaboration
    reqs = db.scalars(select(Requirement).where(Requirement.project_id == p.id)
                      .order_by(Requirement.created_at)).all()
    qs = db.scalars(select(Question).where(Question.project_id == p.id)
                    .order_by(Question.priority.desc(), Question.created_at)).all()
    prices = db.scalars(select(PricingFeature).where(PricingFeature.project_id == p.id)
                        .order_by(PricingFeature.created_at)).all()
    dels = db.scalars(select(Deliverable).where(Deliverable.project_id == p.id)
                      .order_by(Deliverable.created_at)).all()
    responses = db.scalars(select(ClientResponse).where(ClientResponse.project_id == p.id)
                           .order_by(ClientResponse.seq.desc())).all()
    response_metadata = {row.id: json.loads(row.analysis_json or "{}") for row in responses}
    changes = db.scalars(select(ScopeChange).where(ScopeChange.project_id == p.id)
                         .order_by(ScopeChange.created_at.desc())).all()
    conflicts = db.scalars(select(Conflict).where(Conflict.project_id == p.id)
                           .order_by(Conflict.created_at.desc())).all()
    versions = db.scalars(select(BriefVersion).where(BriefVersion.project_id == p.id)
                          .order_by(BriefVersion.version_no.desc())).all()
    latest = db.scalars(select(Requirement).where(
        Requirement.project_id == p.id).order_by(Requirement.created_at.desc())).first()

    from app.services import jobs, planning
    job = jobs.get_latest_job(db, p.id)
    if job and job.status in jobs.ACTIVE_STATUSES:
        job = jobs.get_active_job(db, p.id) or jobs.get_latest_job(db, p.id)
    def operation(batch):
        if not batch:
            return None
        stage, _ = jobs.live_progress(batch)
        messages = {"queued": "Waiting to start…", "planning": "Planning implementation and checking evidence…",
                    "extracting": "Reading the client request…", "evidence": "Checking source evidence…"}
        if batch.stage == "cancelled":
            failure = "Plan synchronization cancelled."
        elif batch.stage == "superseded":
            failure = "Newer project information superseded this operation."
        elif batch.stage == "rejected":
            failure = batch.error
        elif batch.kind == "generate_plan":
            failure = "Plan synchronization failed. Your saved work is available. Retry when ready."
        elif batch.kind == "refresh_brief":
            failure = "Your edit was saved, but the updated brief could not be validated. Retry the brief update."
        elif batch.kind == "process_review":
            failure = "The client's submission is saved, but processing did not finish. Retry the saved operation."
        else:
            failure = "The project analysis could not be completed. Check the request and try again."
        return {"id": batch.id, "kind": batch.kind, "status": batch.status,
                "message": messages.get(stage, "Reviewing evidence and updating the project…")
                           if batch.status in jobs.ACTIVE_STATUSES else "",
                "error": failure if batch.status == "failed" else ""}
    snapshot = p.snapshots[-1] if p.snapshots else None
    draft = next((v for v in versions if v.status == "draft"), None)

    return {
        **project_summary(db, p),
        "suggestion_revision": suggestion_context.build(db, p, collaboration.owner_actor(p, db))["revision"],
        "operation": operation(job),
        "analysis_operation": operation(jobs.get_latest_job(db, p.id, planning=False)),
        "plan_operation": operation(jobs.get_latest_job(db, p.id, planning=True)),
        "plan": planning.read(db, p),
        "request": {
            "text": snapshot.text if snapshot else "",
            "seq": snapshot.seq if snapshot else 0,
            "created_at": iso(snapshot.created_at) if snapshot else None,
            "versions": len(p.snapshots),
        },
        "review_warning": bool(p.analysis_error),
        "sources": ([{"id": s.id, "text": s.text, "kind": "request", "seq": s.seq} for s in p.snapshots]
                    + [{"id": r.id, "text": r.text, "kind": "response", "seq": r.seq} for r in responses]),
        "requirements": [requirement(r) for r in reqs],
        "questions": [{**question(q, response_metadata.get(q.answer_response_id, {}).get("answered_by", "")),
                       "budget_answer": response_metadata.get(q.answer_response_id, {}).get("budget_answer"),
                       "can_edit_answer": not q.answer_response_id or bool(
                           response_metadata.get(q.answer_response_id, {}).get("freelancer_answer")
                       )} for q in qs],
        "pricing": [pricing(x, p.currency) for x in prices],
        "totals": workspace.pricing_totals(p, prices),
        "deliverables": [deliverable(d) for d in dels],
        "responses": [response(r) for r in responses],
        "scope_changes": [scope_change(c, p.currency) for c in changes],
        "conflicts": [conflict(c) for c in conflicts],
        "versions": [brief_version(v) for v in versions],
        "brief": brief_version(draft) if draft else None,
        "brief_shared": bool(p.brief_shared),
        "has_requirement_rows": latest is not None,
    }
