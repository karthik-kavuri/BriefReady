"""Owner-authorized project history and ownership-safe restoration."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db import get_db
from app.models import Project
from app.revision_models import ProjectRevision
from app.services import version_control as versions, collaboration as c, reversals
from app.session import get_project

router = APIRouter(prefix="/projects/{project_id}/history")


def revision(db, project, rid):
    row = db.get(ProjectRevision, rid)
    if not row or row.project_id != project.id:
        raise HTTPException(404, "Project revision not found.")
    return row


def data(db, project, row):
    owner = c.owner_actor(project, db)
    changes = versions.normalize_changes(row.changes)
    reversible = (
        bool(row.before and any(item["section"] != "publications" for item in changes))
        and not reversals.reverted_revision(db, row)
        and reversals.owns_revision(db, owner, row)
    )
    return {"id": row.id, "number": row.number, "parent_id": row.parent_id, "title": row.title,
            "actor_name": row.actor_name, "actor_role": row.actor_role, "created_at": row.created_at,
            "reason": row.reason, "operation": row.operation,
            "reversible": reversible, "original_id": row.original_id,
            "sections": sorted({change["section"] for change in changes})}


@router.get("")
def history(project: Project = Depends(get_project), db: Session = Depends(get_db)):
    rows = db.scalars(select(ProjectRevision).where(ProjectRevision.project_id == project.id)
                      .order_by(ProjectRevision.number.desc())).all()
    return [item for row in rows if (item := data(db, project, row))["sections"]]


@router.get("/{rid}")
def detail(rid: str, compare: str = "", project: Project = Depends(get_project), db: Session = Depends(get_db)):
    row = revision(db, project, rid)
    changes = versions.diff(revision(db, project, compare).after, row.after) if compare else row.changes
    changes = versions.normalize_changes(changes)
    return {**data(db, project, row), "changes": changes}


class Operation(BaseModel):
    operation: str = Field(pattern="^(revert|restore)$")
    current_revision: str
    reason: str = Field(min_length=1, max_length=2000)
    confirmed: bool = False
    request_id: str = ""


def owner_preview(db, project, row, operation):
    owner = c.owner_actor(project, db)
    if operation == "restore":
        raise HTTPException(409, "Restore a revision from its own section history to avoid changing unrelated project content.")
    if operation == "revert" and not reversals.owns_revision(db, owner, row):
        raise HTTPException(403, "You can only revert changes you made.")
    result = reversals.revert_preview(db, project, row)
    if reversals.reverted_revision(db, row):
        result["blockers"] = [*result["blockers"], "This change has already been reverted."]
    return result


@router.get("/{rid}/preview")
def preview(rid: str, operation: str = "revert", project: Project = Depends(get_project), db: Session = Depends(get_db)):
    if operation not in {"restore", "revert"}:
        raise HTTPException(422, "Unknown operation.")
    row = revision(db, project, rid)
    result = owner_preview(db, project, row, operation)
    result.pop("target")
    return {**result, "original": data(db, project, row)}


@router.post("/{rid}")
def execute(rid: str, body: Operation, project: Project = Depends(get_project), db: Session = Depends(get_db)):
    if not body.confirmed or not body.reason.strip():
        raise HTTPException(422, "Confirm the operation and provide its reason.")
    if body.request_id:
        raise HTTPException(409, "Reversal requests are no longer used. Revert your own change directly from history.")
    project = c.write_lock(db, project.id)
    row = revision(db, project, rid)
    owner = c.owner_actor(project, db)
    if body.operation == "restore":
        raise HTTPException(409, "Restore a revision from its own section history to avoid changing unrelated project content.")
    if body.operation == "revert":
        if not reversals.owns_revision(db, owner, row):
            raise HTTPException(403, "You can only revert changes you made.")
        applied, warning = reversals.execute_safe_revert(
            db, project, owner, row, body.current_revision, body.reason,
            activity_kind="project_restored",
            activity_text=f"Reverted revision {row.number}. {body.reason.strip()}",
        )
        return {**data(db, project, applied), "brief_warning": warning}
    raise HTTPException(422, "Unknown history operation.")


@router.post("/{rid}/review")
def review_impact(rid: str, operation: str = "revert",
                  project: Project = Depends(get_project), db: Session = Depends(get_db)):
    from app.agents import collaboration_intelligence as intelligence
    from app.agents.revision_review import ImpactReview
    if operation not in {"revert", "restore"}:
        raise HTTPException(422, "Unknown operation.")
    row = revision(db, project, rid)
    result = owner_preview(db, project, row, operation)
    result.pop("target", None)
    result.pop("current_revision", None)
    if operation == "restore" and (result["conflicts"] or result["dependency_conflicts"]):
        raise HTTPException(409, "This restoration would conflict with later or another person's changes.")
    intelligence.TASKS["revision_impact"] = (
        ImpactReview,
        "Review exact historical changes for semantic dependencies, stakeholder conflicts, brief consistency "
        "and planning risks. Do not invent historical state, approve operations, or set prices."
    )
    assessment = intelligence.run(db, project, "revision_impact", {
        "changes": result["changes"], "completed_work": result["completed_work"],
        "dependency_conflicts": result["dependency_conflicts"],
    })
    db.commit()
    return assessment
