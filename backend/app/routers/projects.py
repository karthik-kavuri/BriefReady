"""Projects, the original request, and requirement editing."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Project, Requirement, RequestSnapshot
from app.ratelimit import limit
from app.schemas import (
    BudgetIn, ProjectCreate, ProjectUpdate, RequestIn, RequirementUpdate,
)
from app.serializers import project_summary, requirement as ser_requirement, workspace_payload
from app.services import currency, jobs, workspace
from app.services.intake import RequestRejected, assess as assess_intake
from app.session import AnonSession, get_project, get_session
from app.routers.deps import owned, suggest_name

router = APIRouter(tags=["projects"])


@router.post("/projects/{project_id}/operations/{job_id}/retry", status_code=202)
def retry_operation(job_id: str, project: Project = Depends(get_project), db: Session = Depends(get_db)):
    """Retry the persisted input rather than asking users to reconstruct an interrupted request."""
    from app.models import AnalysisJob
    from app.services import collaboration
    import json
    project = collaboration.write_lock(db, project.id)
    job = db.get(AnalysisJob, job_id)
    if not job or job.project_id != project.id:
        raise HTTPException(404, "Operation not found.")
    active = jobs.get_active_job(db, project.id)
    if active:
        if active.id != job.id:
            raise HTTPException(409, "Wait for the current operation to finish.")
        return workspace_payload(db, project)
    if job.status != "failed":
        raise HTTPException(409, "Only a failed operation can be retried.")
    payload = json.loads(job.payload_json or "{}")
    payload.setdefault("retry_history", []).append({"stage": job.stage, "error": job.error,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None})
    job.payload_json = json.dumps(payload)
    job.status, job.stage, job.error = "queued", "queued", ""
    job.started_at, job.finished_at = None, None
    job.progress_message = "Retrying the saved operation"
    if job.kind != "generate_plan":
        project.analysis_state, project.analysis_error = "running", ""
    db.commit()
    jobs._start_worker(job.id)
    return workspace_payload(db, project)

SAMPLE_REQUEST = (
    "Build a modern e-commerce website with online payments, a simple admin dashboard "
    "and mobile support. I need it quickly."
)


def _reject_unusable(text: str) -> None:
    """Cheap synchronous gate for async endpoints that return before analysis."""
    assessment = assess_intake(text)
    if assessment.status in {"insufficient", "invalid"}:
        raise HTTPException(
            status_code=422,
            detail=str(RequestRejected(assessment.status, assessment.reason, assessment.suggestion)),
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
    code = payload.currency.upper()
    if code not in currency.CODES:
        raise HTTPException(status_code=422, detail="Choose a supported ISO currency.")
    name = payload.name.strip() or suggest_name(payload.request_text)
    project = Project(
        session_id=session.id,
        name=name[:200],
        currency=code,
        rate_per_inr=str(payload.rate_per_inr) if payload.rate_per_inr is not None else None,
        client_name=payload.client_name.strip()[:200],
        status="draft",
    )
    db.add(project)
    db.commit()

    if async_mode and payload.request_text.strip():
        try:
            _reject_unusable(payload.request_text)
        except HTTPException:
            db.delete(project)
            db.commit()
            raise
        jobs.enqueue_job(db, project, "analyze_request", {
            "text": payload.request_text, "origin": "paste",
        })
        response.status_code = 202
        return workspace_payload(db, project)

    if payload.request_text.strip():
        try:
            workspace.analyze_request(db, project, payload.request_text)
            jobs.refresh_existing_plan(db, project)
        except RequestRejected as exc:
            db.delete(project)
            db.commit()
            raise HTTPException(status_code=422, detail=str(exc)) from None
    return workspace_payload(db, project)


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
        jobs.enqueue_job(db, project, "analyze_request", {
            "text": SAMPLE_REQUEST, "origin": "sample",
        })
        response.status_code = 202
        return workspace_payload(db, project)
    workspace.analyze_request(db, project, SAMPLE_REQUEST, origin="sample")
    jobs.refresh_existing_plan(db, project)
    return workspace_payload(db, project)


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


@router.get("/projects/{project_id}/events")
async def project_events(project_id: str, request: Request, response: Response):
    """Authenticated owner refresh stream for live workspace updates."""
    from app import events
    from app.db import SessionLocal
    from app.session import get_session, require_project
    with SessionLocal() as db:
        session = get_session(request, response, db)
        require_project(db, project_id, session.id)
    return events.stream(request)


@router.patch("/projects/{project_id}")
def update_project(
    payload: ProjectUpdate,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    if payload.currency and payload.currency.upper() != project.currency:
        target = payload.currency.upper()
        if target not in currency.CODES:
            raise HTTPException(status_code=422, detail="Choose a supported ISO currency.")
        if jobs.get_active_job(db, project.id):
            raise HTTPException(status_code=409, detail="Wait for project analysis to finish before changing currency.")
        if any(row.status == "open" and row.field == "budget" for row in project.conflicts):
            raise HTTPException(status_code=409, detail="Resolve open budget conflicts before changing currency.")
        records = [(row, "price_paise") for row in project.pricing if row.price_paise]
        records.extend((row, field) for row in project.scope_changes
                       for field in ("price_impact_paise", "applied_cost_delta") if getattr(row, field))
        if project.client_budget_paise is not None:
            records.append((project, "client_budget_paise"))
        if records and not payload.conversion_rate:
            raise HTTPException(status_code=409, detail=f"Enter the conversion rate in {target} per {project.currency} to change existing amounts.")
        for row, field in records:
            value = currency.minor(currency.major(getattr(row, field), project.currency) * payload.conversion_rate, target)
            if abs(value) > 9_007_199_254_740_991:
                raise HTTPException(status_code=422, detail="Converted amount exceeds the supported range.")
            setattr(row, field, value)
        if project.client_budget_paise is not None:
            project.budget_source = "manual"
            label = currency.format_amount(project.client_budget_paise, target)
            for requirement in project.requirements:
                if requirement.status == "active" and requirement.category == "confirmed" and requirement.field == "budget":
                    requirement.value = label
            for question in project.questions:
                if question.status == "answered" and question.field == "budget":
                    question.answer = label
        project.currency = target
        project.rate_per_inr = None
    if payload.rate_per_inr is not None:
        project.rate_per_inr = str(payload.rate_per_inr)
        from app.services.pricing import project_hint
        for row in project.pricing:
            if row.origin == "estimate" and row.reason.startswith("Enter a "):
                row.price_paise, row.reason = project_hint(project, row.name)
    if payload.status is not None:
        project.status = payload.status
    if payload.name is not None:
        if not payload.name.strip():
            raise HTTPException(status_code=400, detail="Project name cannot be empty")
        project.name = payload.name.strip()[:200]
    if payload.client_name is not None:
        project.client_name = payload.client_name.strip()[:200]
    if payload.client_budget_inr is not None:
        project.client_budget_paise = currency.minor(payload.client_budget_inr, project.currency)
        project.budget_source = "manual"
    db.commit()
    jobs.refresh_documents(db, project)
    if payload.currency or payload.client_budget_inr is not None:
        jobs.refresh_existing_plan(db, project)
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
        _reject_unusable(payload.text)
        job, _ = jobs.enqueue_job(db, project, "analyze_request", {
            "text": payload.text, "origin": "edit",
        })
        import json
        if (job.kind not in {"analyze_request", "reanalyze"}
                or json.loads(job.payload_json).get("text", "").strip() != payload.text.strip()):
            raise HTTPException(status_code=409, detail="Wait for the current operation to finish before updating the request.")
        response.status_code = 202
        return workspace_payload(db, project)
    try:
        workspace.analyze_request(db, project, payload.text, origin="edit")
        jobs.refresh_existing_plan(db, project)
    except RequestRejected as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return workspace_payload(db, project)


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
            return workspace_payload(db, project)
    snapshot = project.snapshots[-1] if project.snapshots else None
    if not snapshot:
        raise HTTPException(status_code=400, detail="There is no request to analyse yet")
    if async_mode:
        _reject_unusable(snapshot.text)
        jobs.enqueue_job(db, project, "reanalyze", {
            "text": snapshot.text, "origin": "reanalyze",
        })
        response.status_code = 202
        return workspace_payload(db, project)
    try:
        workspace.analyze_request(db, project, snapshot.text, origin="reanalyze")
        jobs.refresh_existing_plan(db, project)
    except RequestRejected as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return workspace_payload(db, project)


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
    workspace.reconcile_request_scope(db, project)
    workspace.ensure_pricing(db, project)
    jobs.refresh_documents(db, project)
    jobs.refresh_existing_plan(db, project)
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
    workspace.reconcile_request_scope(db, project)
    db.commit()
    jobs.refresh_documents(db, project)
    jobs.refresh_existing_plan(db, project)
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
    jobs.refresh_documents(db, project)
    jobs.refresh_existing_plan(db, project)
    return workspace_payload(db, project)
