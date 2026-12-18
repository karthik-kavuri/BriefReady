"""Stable authoritative planning inputs and a common progress calculation."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.graph import compute_input_hash
from app.models import Project, Requirement

NON_IMPLEMENTATION = {
    "budget", "deadline", "event_date", "delivery_deadline", "launch_target",
    "content_ownership", "client_responsibility", "developer_responsibility",
}


def confirmed_sources(db: Session, project_id: str) -> dict:
    rows = db.scalars(select(Requirement).where(
        Requirement.project_id == project_id, Requirement.status == "active",
        Requirement.category == "confirmed", Requirement.field.not_in(NON_IMPLEMENTATION),
    ).order_by(Requirement.id))
    return {row.id: {"field": row.field, "title": row.title, "value": row.value, "quote": row.quote} for row in rows}


def collect(db: Session, project: Project) -> dict:
    sources = confirmed_sources(db, project.id)
    rows = sorted((row for row in project.requirements if row.status == "active"), key=lambda row: row.id)
    questions = sorted((q for q in project.questions if not q.dismissed), key=lambda q: q.id)
    scope = sorted((c for c in project.scope_changes if c.applied and c.decision == "yes"), key=lambda c: c.id)
    snapshot = project.snapshots[-1] if project.snapshots else None
    draft = next((row for row in project.briefs if row.status == "draft"), None)
    return {
        "request": snapshot.text if snapshot else "",
        "sources": sources,
        "provenance": {row.id: {
            "evidence_id": row.response_id or row.snapshot_id, "source_kind": "response" if row.response_id else "request",
            "quote": row.quote,
            "question_ids": [q.id for q in questions if q.status == "answered" and (
                q.requirement_id == row.id or (row.response_id and q.answer_response_id == row.response_id
                                              and (q.field == row.field or q.answer_quote == row.quote)))],
            "scope_ids": [c.id for c in scope if c.feature_name.casefold() == row.title.casefold()],
        } for row in rows if row.id in sources},
        "exclusions": [{"id": row.id, "title": row.title, "quote": row.quote}
                       for row in rows if row.category == "excluded"],
        "pending": [
            *[{"id": row.id, "title": row.title, "value": row.value, "quote": row.quote,
               "field": row.field, "kind": "requirement"}
              for row in rows if row.category in {"missing", "unclear"}],
            *[{"id": row.id, "title": row.text, "value": row.text, "quote": row.text,
               "field": row.field, "requirement_id": row.requirement_id, "kind": "question"}
              for row in questions if row.status == "open"],
        ],
        "context": [{"id": row.id, "field": row.field, "title": row.title, "value": row.value, "quote": row.quote}
                    for row in rows if row.category == "confirmed" and row.field in NON_IMPLEMENTATION],
        "decisions": [{"id": q.id, "requirement_id": q.requirement_id, "question": q.text, "answer": q.answer,
                       "quote": q.answer_quote, "source_id": q.answer_response_id}
                      for q in questions if q.status == "answered"],
        "approved_changes": [{"id": row.id, "feature": row.feature_name, "change": row.change_type,
                              "decision": row.decision, "applied": row.applied,
                              "previous": row.previous_scope, "accepted": row.proposed_scope, "quote": row.quote}
                             for row in scope],
        "budget": {"currency": project.currency, "agreed_minor": project.client_budget_paise,
                   "constraints": sorted((row.requirement_id or row.name, row.essential, row.included, row.priority)
                                         for row in project.pricing if not row.archived)},
        "brief": {key: val for key, val in (draft.sections if draft else {}).items()
                  if key in {"overview", "objectives", "scope", "exclusions", "deliverables"}},
        "legacy_deliverables": [{"id": row.id, "title": row.text, "done": row.done}
                                for row in project.deliverables if row.origin == "confirmed"],
    }


def revision(evidence: dict) -> str:
    # Document rewrites of the same authority must not start another planning job.
    return compute_input_hash({key: value for key, value in evidence.items() if key != "brief"})


def active_tasks(plan):
    sources = set(plan.get("source_labels", {}))
    phases = {row["id"] for row in plan["phases"] if not row.get("archived")}
    return [row for row in plan["tasks"] if not row.get("archived") and row.get("state") != "proposed"
            and row["phase_id"] in phases and set(row["source_ids"]) <= sources]


def progress(tasks):
    leaves = [step for row in tasks for step in (row["steps"] or [row])]
    done = sum(bool(step["done"]) for step in leaves)
    return {"total": len(leaves), "completed": done,
            "percent": (200 * done + len(leaves)) // (2 * len(leaves)) if leaves else 0}
