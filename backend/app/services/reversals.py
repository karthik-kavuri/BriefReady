"""Ownership-safe personal reversals shared by owner history and client changes."""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select

from app.collaboration_models import CollaborationReview
from app.models import AnalysisJob
from app.revision_models import ProjectRevision
from app.services import ai, collaboration as c, jobs, version_control as versions



def reverted_revision(db, row):
    return db.scalar(select(ProjectRevision.id).where(
        ProjectRevision.project_id == row.project_id,
        ProjectRevision.original_id == row.id,
        ProjectRevision.operation == "revert",
    ))


def client_scope_review(db, row):
    """Return the accepted client scope proposal that produced this revision, if any."""
    reviews = db.scalars(select(CollaborationReview).where(
        CollaborationReview.project_id == row.project_id,
        CollaborationReview.kind == "scope",
        CollaborationReview.status == "accepted",
    )).all()
    for review in reviews:
        if review.details.get("applied_revision_id") == row.id:
            return review
        change_id = review.details.get("scope_change_id")
        if change_id and any(
            change.get("section") == "scope_changes" and change.get("entity") == change_id
            for change in row.changes
        ):
            return review
    return None


def owns_revision(db, actor, row) -> bool:
    """Only the person who made the content change owns its reversal.

    A client's accepted scope proposal is attributed to that client even though
    the freelancer confirmed the decision that applied it. A revision directly
    authored by the freelancer therefore cannot be reverted by the freelancer
    when it applies a client's accepted proposal.
    """
    proposal = client_scope_review(db, row)
    if actor.owner:
        return row.actor_id == actor.id and proposal is None
    if row.actor_id == actor.id:
        return True
    return bool(proposal and proposal.actor_id == actor.id)


def personal_revisions(db, project, actor):
    rows = db.scalars(select(ProjectRevision).where(
        ProjectRevision.project_id == project.id,
    ).order_by(ProjectRevision.number.desc())).all()
    return [row for row in rows if owns_revision(db, actor, row)]


def revert_preview(db, project, row):
    result = versions.preview(db, project, row, "revert")
    head = versions.latest(db, project.id)
    result["current_revision"] = head.id if head else ""
    result["blockers"] = blockers(result)
    return result


def restore_ownership_conflicts(db, project, row, preview):
    """A restoration may not silently undo content changed by another actor."""
    if not preview.get("changes"):
        return []
    owner = c.owner_actor(project, db)
    later = db.scalars(select(ProjectRevision).where(
        ProjectRevision.project_id == project.id,
        ProjectRevision.number > row.number,
    ).order_by(ProjectRevision.number)).all()
    conflicts = []
    seen = set()
    for revision in later:
        if owns_revision(db, owner, revision):
            continue
        for change in revision.changes:
            for target in preview["changes"]:
                if change.get("section") != target.get("section") or change.get("entity") != target.get("entity"):
                    continue
                left, right = change.get("field"), target.get("field")
                if left is not None and right is not None and left != right:
                    continue
                message = f"Restoring would undo a change made by {revision.actor_name}."
                key = (message, target.get("section"), target.get("entity"), target.get("field"))
                if key in seen:
                    continue
                seen.add(key)
                conflicts.append({
                    "section": target.get("section"), "entity": target.get("entity"),
                    "field": target.get("field"), "before": target.get("before"),
                    "after": message, "message": message,
                })
    return conflicts


def blockers(preview):
    reasons = [
        item.get("message") or (
            f"Later decisions changed {item.get('section', 'project data')}."
            f"{item.get('field') or ''}".rstrip(".")
        )
        for item in preview.get("conflicts", [])
    ]
    reasons.extend(f"Dependent work needs this change: {item}" for item in preview.get("dependency_conflicts", []))
    reasons.extend(f"Completed work depends on this change: {item}" for item in preview.get("completed_work", []))
    reasons.extend(preview.get("contract_conflicts", []))
    return reasons


def revert_error(preview):
    reasons = blockers(preview)
    if not reasons:
        return "Cannot safely revert this change."
    return "Cannot safely revert this change: " + " ".join(reasons)


def apply_revert(db, project, actor, row, preview, active_jobs, reason, *, activity_kind, activity_text, details=None):
    for job in active_jobs:
        job.status, job.stage = "failed", "superseded"
    reason = reason.strip() or f"Directly reverted personal change {row.number}."
    db.info["revision_meta"] = {
        "actor_id": actor.id, "actor_name": actor.name, "actor_role": actor.role,
        "title": f"{actor.name} reverted personal change {row.number}",
        "operation": "revert", "original_id": row.id, "reason": reason,
    }
    versions.apply(db, project, preview["target"])
    c.record(db, project, actor, activity_kind, activity_text, entity=row.id,
             permission="reversal", details={"original_revision_id": row.id, **(details or {})})
    from app.services import live_brief
    live_brief.sync_shared_revision(db, project, actor=actor)
    db.commit()
    applied = versions.latest(db, project.id)
    warning = ""
    try:
        jobs.refresh_documents(db, project)
    except (ai.AIUnavailable, ValueError) as exc:
        warning = str(exc)
    jobs.refresh_existing_plan(db, project, "personal_reversal")
    return applied, warning


def execute_safe_revert(db, project, actor, row, current_revision, reason, *, activity_kind, activity_text):
    """Validate ownership, conflicts and freshness, then apply a personal revert."""
    if not owns_revision(db, actor, row):
        raise HTTPException(403, "You can only revert changes you made.")
    if reverted_revision(db, row):
        raise HTTPException(409, "This change has already been reverted.")
    head = versions.latest(db, project.id)
    if not head or head.id != current_revision:
        raise HTTPException(409, "Project changed. Reload the impact preview.")
    preview = revert_preview(db, project, row)
    if blockers(preview):
        raise HTTPException(409, revert_error(preview))
    if not preview["changes"]:
        raise HTTPException(409, "This change has no remaining project content to revert.")
    active = db.scalars(select(AnalysisJob).where(
        AnalysisJob.project_id == project.id,
        AnalysisJob.status.in_(jobs.ACTIVE_STATUSES),
    )).all()
    if any(job.kind != "generate_plan" for job in active):
        raise HTTPException(409, "Wait for the current project update, then reload the impact preview.")
    return apply_revert(db, project, actor, row, preview, active, reason,
                        activity_kind=activity_kind, activity_text=activity_text)
