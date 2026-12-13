"""JSON shapes returned by the API. Kept in one place so the frontend and the
tests agree on a single contract."""
from __future__ import annotations

import json
from datetime import timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    BriefVersion, ClientResponse, Conflict, Deliverable, PricingFeature, Project,
    Question, Requirement, ScopeChange,
)
from app.services import workspace
from app.services.rules import _fmt_inr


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


def question(q: Question) -> dict:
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
        "dismissed": q.dismissed,
    }


def pricing(p: PricingFeature) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "description": p.description,
        "reason": p.reason,
        "price_paise": p.price_paise,
        "price_inr": round(p.price_paise / 100, 2),
        "essential": p.essential,
        "priority": p.priority,
        "included": p.included,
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


def scope_change(c: ScopeChange) -> dict:
    return {
        "id": c.id,
        "feature_name": c.feature_name,
        "change_type": c.change_type,
        "previous_scope": c.previous_scope,
        "proposed_scope": c.proposed_scope,
        "description": c.description,
        "quote": c.quote,
        "price_impact_paise": c.price_impact_paise,
        "price_impact_label": (_fmt_inr(abs(c.price_impact_paise)) if c.price_impact_paise else ""),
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
    return {
        "latest_response": response(latest_response) if latest_response else None,
        "id": p.id,
        "name": p.name,
        "client_name": p.client_name,
        "status": p.status,
        "created_at": iso(p.created_at),
        "updated_at": iso(p.updated_at),
        "budget_paise": p.client_budget_paise,
        "stats": stats,
    }


def workspace_payload(db: Session, p: Project) -> dict:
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
    changes = db.scalars(select(ScopeChange).where(ScopeChange.project_id == p.id)
                         .order_by(ScopeChange.created_at.desc())).all()
    conflicts = db.scalars(select(Conflict).where(Conflict.project_id == p.id)
                           .order_by(Conflict.created_at.desc())).all()
    versions = db.scalars(select(BriefVersion).where(BriefVersion.project_id == p.id)
                          .order_by(BriefVersion.version_no.desc())).all()
    latest = db.scalars(select(Requirement).where(
        Requirement.project_id == p.id).order_by(Requirement.created_at.desc())).first()

    snapshot = p.snapshots[-1] if p.snapshots else None
    draft = next((v for v in versions if v.status == "draft"), None)

    return {
        **project_summary(db, p),
        "request": {
            "text": snapshot.text if snapshot else "",
            "seq": snapshot.seq if snapshot else 0,
            "created_at": iso(snapshot.created_at) if snapshot else None,
            "versions": len(p.snapshots),
        },
        "analysis_state": p.analysis_state,
        "analysis_error": p.analysis_error,
        "analysis_model": p.last_model,
        "sources": ([{"id": s.id, "text": s.text, "kind": "request", "seq": s.seq} for s in p.snapshots]
                    + [{"id": r.id, "text": r.text, "kind": "response", "seq": r.seq} for r in responses]),
        "requirements": [requirement(r) for r in reqs],
        "questions": [question(q) for q in qs],
        "pricing": [pricing(x) for x in prices],
        "totals": workspace.pricing_totals(p, prices),
        "deliverables": [deliverable(d) for d in dels],
        "responses": [response(r) for r in responses],
        "scope_changes": [scope_change(c) for c in changes],
        "conflicts": [conflict(c) for c in conflicts],
        "versions": [brief_version(v) for v in versions],
        "brief": brief_version(draft) if draft else None,
        "has_requirement_rows": latest is not None,
    }
