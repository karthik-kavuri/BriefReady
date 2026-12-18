"""Session-scoped planner generation and editing."""
from datetime import datetime, timezone
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.graph import compute_input_hash
from app.agents.project_planner import Plan
from app.db import get_db
from app.models import Project
from app.planning_models import PlanRevision
from app.ratelimit import limit
from app.serializers import workspace_payload
from app.services import jobs, planning
from app.session import get_project

router = APIRouter(tags=["planner"])


@router.post("/projects/{project_id}/plan", status_code=202)
def generate_plan(request: Request, phase: str = "", project: Project = Depends(get_project), db: Session = Depends(get_db)):
    limit(request, "analyze", 3)
    job, _ = jobs.enqueue_job(db, project, "generate_plan", {"phase": phase, "evidence_revision": planning.read(db, project)["source_revision"]})
    if job.kind != "generate_plan":
        raise HTTPException(status_code=409, detail="Wait for the current project analysis to finish.")
    return workspace_payload(db, project)


@router.put("/projects/{project_id}/plan")
def edit_plan(plan: Plan, revision: str, project: Project = Depends(get_project), db: Session = Depends(get_db)):
    planning.save_edits(db, project.id, revision, plan)
    return workspace_payload(db, project)


class PlanEdit(BaseModel):
    plan: Plan
    revision: str
    release: dict[str, list[str]] = Field(default_factory=dict, max_length=160)
    resolve: dict[str, str] = Field(default_factory=dict, max_length=160)


@router.patch("/projects/{project_id}/plan")
def edit_protected_plan(payload: PlanEdit, project: Project = Depends(get_project), db: Session = Depends(get_db)):
    planning.save_edits(db, project.id, payload.revision, payload.plan, payload.release, payload.resolve)
    return workspace_payload(db, project)


@router.get("/projects/{project_id}/plan/history")
def history(project: Project = Depends(get_project), db: Session = Depends(get_db)):
    rows = db.scalars(select(PlanRevision).where(PlanRevision.project_id == project.id)
                      .order_by(PlanRevision.version.desc()).limit(50))
    return [{"id": row.id, "version": row.version, "origin": row.origin, "summary": row.summary,
             "evidence_revision": row.evidence_revision, "created_at": row.created_at} for row in rows]


@router.get("/projects/{project_id}/plan/history/{revision_id}")
def revision_detail(revision_id: str, project: Project = Depends(get_project), db: Session = Depends(get_db)):
    row = db.get(PlanRevision, revision_id)
    if not row or row.project_id != project.id:
        raise HTTPException(404, "Plan revision not found.")
    return {"version": row.version, "origin": row.origin, "summary": row.summary,
            "created_at": row.created_at, "plan": json.loads(row.content)}


@router.post("/projects/{project_id}/plan/history/{revision_id}/use")
def use_revision(revision_id: str, revision: str, project: Project = Depends(get_project), db: Session = Depends(get_db)):
    project_id = project.id
    db.rollback()
    project = planning.lock_project(db, project_id)
    if revision != compute_input_hash(planning.current(project)):
        raise HTTPException(409, "The plan was updated. Reload history and retry.")
    job = jobs.get_active_job(db, project.id)
    if job and job.kind == "generate_plan":
        raise HTTPException(409, "Wait for plan synchronization to finish before using a revision.")
    row = db.get(PlanRevision, revision_id)
    if not row or row.project_id != project.id:
        raise HTTPException(404, "Plan revision not found.")
    snapshot = json.loads(row.content)
    planning.structure(snapshot)
    current = planning.current(project)
    if planning.structure(snapshot).model_dump() == planning.structure(current).model_dump():
        raise HTTPException(409, "This plan revision is already current.")
    planning.write_revision(
        db, project, current, snapshot, "restore", f"Restored plan revision {row.version}",
    )
    db.commit()
    return workspace_payload(db, project)


@router.delete("/projects/{project_id}/plan/generation")
def cancel_generation(project: Project = Depends(get_project), db: Session = Depends(get_db)):
    project_id = project.id
    db.rollback()
    project = planning.lock_project(db, project_id)
    job = jobs.get_active_job(db, project_id)
    if not job or job.kind != "generate_plan":
        raise HTTPException(status_code=409, detail="There is no active plan generation.")
    job.status = "failed"
    job.stage = "cancelled"
    job.finished_at = datetime.now(timezone.utc)
    db.commit()
    return workspace_payload(db, project)
