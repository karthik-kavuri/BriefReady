"""Projects, the original request, and requirement editing."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AnalysisJob, Project, Requirement, RequestSnapshot
from app.ratelimit import limit
from app.schemas import (
    BudgetIn, ProjectCreate, ProjectUpdate, RequestIn, RequirementUpdate,
)
from app.serializers import (
    analysis_job as ser_job, project_summary, requirement as ser_requirement, workspace_payload,
)
from app.services import jobs, workspace
from app.session import AnonSession, get_project, get_session
from app.routers.deps import owned, suggest_name

router = APIRouter(tags=["projects"])

SAMPLE_REQUEST = (
    "Build a modern e-commerce website with online payments, a simple admin dashboard "
    "and mobile support. I need it quickly."
)


@router.post("/projects", status_code=201)
def create_project(
    payload: ProjectCreate,
    request: Request,
    response: Response,
    async_mode: bool = Query(default=False, alias="async"),
    session: AnonSession = Depends(get_session),
    db: Session = Depends(get_db),
):
    limit(request, "write", 5)
    name = payload.name.strip() or suggest_name(payload.request_text)
    project = Project(
        session_id=session.id,
        name=name[:200],
        client_name=payload.client_name.strip()[:200],
        status="draft",
    )
    db.add(project)
    db.commit()

    if async_mode and payload.request_text.strip():
        job, _ = jobs.enqueue_job(db, project, "analyze_request", {
            "text": payload.request_text, "origin": "paste",
        })
        response.status_code = 202
        return {**workspace_payload(db, project), "job": ser_job(job)}

    diagnostic = None
    if payload.request_text.strip():
        diagnostic = workspace.analyze_request(db, project, payload.request_text)
    return {**workspace_payload(db, project), "diagnostic": diagnostic}


@router.post("/projects/sample", status_code=201)
def create_sample(
    request: Request,
    response: Response,
    async_mode: bool = Query(default=False, alias="async"),
    session: AnonSession = Depends(get_session),
    db: Session = Depends(get_db),
):
    limit(request, "write", 5)
    project = Project(
        session_id=session.id,
        name="Lumen Store - e-commerce site",
        client_name="Sample client",
        status="draft",
    )
    db.add(project)
    db.commit()
    if async_mode:
        job, _ = jobs.enqueue_job(db, project, "analyze_request", {
            "text": SAMPLE_REQUEST, "origin": "sample",
        })
        response.status_code = 202
        return {**workspace_payload(db, project), "job": ser_job(job)}
    diagnostic = workspace.analyze_request(db, project, SAMPLE_REQUEST, origin="sample")
    return {**workspace_payload(db, project), "diagnostic": diagnostic}


@router.get("/projects")
def list_projects(
    q: str = Query(default="", max_length=120),
    session: AnonSession = Depends(get_session),
    db: Session = Depends(get_db),
):
    stmt = select(Project).where(Project.session_id == session.id)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Project.name.ilike(like), Project.client_name.ilike(like)))
    rows = db.scalars(stmt.order_by(Project.updated_at.desc())).all()
    return {"projects": [project_summary(db, p) for p in rows]}


@router.get("/projects/{project_id}")
def get_project_detail(
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    return workspace_payload(db, project)


@router.get("/projects/{project_id}/jobs/{job_id}")
def get_job_status(
    job_id: str,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    jobs.reconcile_stalled_jobs(db, project.id)
    job = db.get(AnalysisJob, job_id)
    if not job or job.project_id != project.id:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"job": ser_job(job), "project": workspace_payload(db, project)}


@router.patch("/projects/{project_id}")
def update_project(
    payload: ProjectUpdate,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    if payload.name is not None:
        if not payload.name.strip():
            raise HTTPException(status_code=400, detail="Project name cannot be empty")
        project.name = payload.name.strip()[:200]
    if payload.client_name is not None:
        project.client_name = payload.client_name.strip()[:200]
    if payload.client_budget_inr is not None:
        project.client_budget_paise = int(round(payload.client_budget_inr * 100))
        project.budget_source = "manual"
    db.commit()
    workspace.refresh_brief(db, project)
    return workspace_payload(db, project)


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    db.delete(project)
    db.commit()
    return None


@router.post("/projects/{project_id}/request")
def replace_request(
    payload: RequestIn,
    request: Request,
    response: Response,
    async_mode: bool = Query(default=False, alias="async"),
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    limit(request, "analyze", 3)
    if async_mode:
        job, _ = jobs.enqueue_job(db, project, "analyze_request", {
            "text": payload.text, "origin": "edit",
        })
        response.status_code = 202
        return {**workspace_payload(db, project), "job": ser_job(job)}
    diagnostic = workspace.analyze_request(db, project, payload.text, origin="edit")
    return {**workspace_payload(db, project), "diagnostic": diagnostic}


@router.post("/projects/{project_id}/reanalyze")
def reanalyze(
    request: Request,
    response: Response,
    async_mode: bool = Query(default=False, alias="async"),
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    limit(request, "analyze", 3)
    if async_mode:
        active = jobs.get_active_job(db, project.id)
        if active:
            response.status_code = 202
            return {**workspace_payload(db, project), "job": ser_job(active)}
    snapshot = project.snapshots[-1] if project.snapshots else None
    if not snapshot:
        raise HTTPException(status_code=400, detail="There is no request to analyse yet")
    if async_mode:
        job, _ = jobs.enqueue_job(db, project, "reanalyze", {
            "text": snapshot.text, "origin": "reanalyze",
        })
        response.status_code = 202
        return {**workspace_payload(db, project), "job": ser_job(job)}
    diagnostic = workspace.analyze_request(db, project, snapshot.text, origin="reanalyze")
    return {**workspace_payload(db, project), "diagnostic": diagnostic}


@router.patch("/requirements/{requirement_id}")
def update_requirement(
    requirement_id: str,
    payload: RequirementUpdate,
    session: AnonSession = Depends(get_session),
    db: Session = Depends(get_db),
):
    req = owned(db, Requirement, requirement_id, session)
    if payload.title is not None:
        req.title = payload.title.strip()[:300] or req.title
    if payload.value is not None:
        req.value = payload.value[:2000]
    if payload.category is not None:
        req.category = payload.category
    req.origin = "manual"
    db.commit()
    project = db.get(Project, req.project_id)
    workspace.refresh_brief(db, project)
    return ser_requirement(req)


@router.delete("/requirements/{requirement_id}", status_code=204)
def delete_requirement(
    requirement_id: str,
    session: AnonSession = Depends(get_session),
    db: Session = Depends(get_db),
):
    req = owned(db, Requirement, requirement_id, session)
    project = db.get(Project, req.project_id)
    db.delete(req)
    db.commit()
    workspace.refresh_brief(db, project)
    return None


@router.delete("/projects/{project_id}/request")
def clear_request(
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    # The visible request is cleared while old source snapshots remain intact.
    from sqlalchemy import func
    seq = (db.scalar(select(func.max(RequestSnapshot.seq)).where(RequestSnapshot.project_id == project.id)) or 0) + 1
    db.add(RequestSnapshot(project_id=project.id, seq=seq, text="", origin="cleared"))
    for req in project.requirements:
        if not req.response_id and req.origin != "manual":
            req.status = "superseded"
    project.analysis_state = "empty"
    workspace.reconcile_request_scope(db, project)
    db.commit()
    workspace.refresh_brief(db, project)
    return workspace_payload(db, project)
