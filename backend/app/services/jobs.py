"""Background job runner and lifecycle management for long-running AI analysis."""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timezone

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app import events
from app.models import AnalysisJob, Project
from app.services import ai, workspace
from app.services.intake import RequestRejected
from app.services.runtime_metrics import trace, traced_job

log = logging.getLogger("briefready.jobs")

ACTIVE_STATUSES = ("queued", "running")
_PROGRESS_LOCK = threading.Lock()
_JOB_PROGRESS: dict[str, tuple[str, str]] = {}


def live_progress(job: AnalysisJob) -> tuple[str, str]:
    if job.status in ACTIVE_STATUSES:
        with _PROGRESS_LOCK:
            if job.id in _JOB_PROGRESS:
                return _JOB_PROGRESS[job.id]
    return job.stage, job.progress_message


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def reconcile_stalled_jobs(db: Session, project_id: str | None = None) -> None:
    """Fail any queued/running job that exceeded the configurable worker safety limit."""
    limit_seconds = float(settings.analysis_job_timeout_seconds)
    if limit_seconds <= 0:
        return
    stmt = select(AnalysisJob).where(AnalysisJob.status.in_(ACTIVE_STATUSES))
    if project_id:
        stmt = stmt.where(AnalysisJob.project_id == project_id)
    active = db.scalars(stmt).all()
    if not active:
        return
    now = _utcnow()
    changed = False
    for job in active:
        ref = _aware(job.started_at or job.created_at)
        if not ref:
            continue
        elapsed = (now - ref).total_seconds()
        if elapsed > limit_seconds:
            msg = (
                f"Analysis exceeded the {int(limit_seconds)}s worker safety limit and was stopped. "
                "Please try again."
            )
            job.status = "failed"
            job.stage = "failed"
            job.progress_message = "Timed out"
            job.error = msg
            job.finished_at = now
            project = db.get(Project, job.project_id)
            if project and project.analysis_state == "running":
                project.analysis_state = "failed"
                project.analysis_error = msg
            changed = True
            log.warning("Job %s stalled after %.1fs (limit=%ss); marked failed", job.id, elapsed, limit_seconds)
    if changed:
        db.commit()


def fail_interrupted_jobs_on_startup(db: Session) -> None:
    """Mark any jobs left in queued/running across a server restart as failed."""
    rows = db.scalars(select(AnalysisJob).where(AnalysisJob.status.in_(ACTIVE_STATUSES))).all()
    if not rows:
        return
    now = _utcnow()
    msg = "Analysis was interrupted by a server restart. Please try again."
    for job in rows:
        payload = json.loads(job.payload_json or "{}")
        payload.setdefault("restart_history", []).append({"stage": job.stage, "status": job.status,
            "started_at": job.started_at.isoformat() if job.started_at else None})
        job.payload_json = json.dumps(payload)
        if job.kind in {"generate_plan", "process_review", "refresh_brief"}:
            job.status, job.stage, job.started_at = "queued", "queued", None
            job.progress_message = "Ready to resume saved processing"
            continue
        job.status = "failed"
        job.stage = "failed"
        job.progress_message = "Interrupted"
        job.error = msg
        job.finished_at = now
        project = db.get(Project, job.project_id)
        if project and project.analysis_state == "running":
            project.analysis_state = "failed"
            project.analysis_error = msg
    db.commit()
    for job in rows:
        if job.status == "queued":
            _start_worker(job.id)
    log.info("Reconciled %d interrupted background job(s) on startup", len(rows))


def get_active_job(db: Session, project_id: str) -> AnalysisJob | None:
    reconcile_stalled_jobs(db, project_id)
    return db.scalars(
        select(AnalysisJob)
        .where(AnalysisJob.project_id == project_id, AnalysisJob.status.in_(ACTIVE_STATUSES))
        .order_by(AnalysisJob.created_at.desc())
    ).first()


def get_latest_job(db: Session, project_id: str, *, planning: bool | None = None) -> AnalysisJob | None:
    query = select(AnalysisJob).where(AnalysisJob.project_id == project_id)
    if planning is not None:
        query = query.where(AnalysisJob.kind == "generate_plan" if planning else AnalysisJob.kind != "generate_plan")
    return db.scalars(query.order_by(AnalysisJob.created_at.desc(), AnalysisJob.id.desc())).first()


def enqueue_job(db: Session, project: Project, kind: str, payload: dict) -> tuple[AnalysisJob, bool]:
    """Queue a background job unless one is already active for this project."""
    pid = project.id
    reconcile_stalled_jobs(db, pid)
    if db.bind.dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
    db.execute(select(Project.id).where(Project.id == pid).with_for_update()).scalar_one()
    existing = db.scalars(select(AnalysisJob).where(
        AnalysisJob.project_id == pid, AnalysisJob.status.in_(ACTIVE_STATUSES),
    )).first()
    if existing is not None:
        if existing.kind == "generate_plan" and kind != "generate_plan":
            existing.status, existing.stage, existing.finished_at = "failed", "superseded", _utcnow()
        else:
            db.commit()
            return existing, False

    job = AnalysisJob(
        project_id=project.id,
        kind=kind,
        status="queued",
        stage="queued",
        progress_message="Waiting to start…",
        payload_json=json.dumps(payload, ensure_ascii=False),
    )
    if kind != "generate_plan":
        project.analysis_state = "running"
        project.analysis_error = ""
    db.add(job)
    db.commit()
    db.refresh(job)

    _start_worker(job.id)
    events.publish()
    return job, True


def _start_worker(job_id):
    threading.Thread(target=_run_job, args=(job_id,), daemon=True, name=f"briefready-job-{job_id[:8]}").start()


def _update_progress(job_id: str, stage: str, message: str) -> None:
    value = (stage, message[:300])
    with _PROGRESS_LOCK:
        changed = _JOB_PROGRESS.get(job_id) != value
        _JOB_PROGRESS[job_id] = value
    if changed:
        events.publish()


@traced_job
def _run_job(job_id: str) -> None:
    t0 = time.monotonic()
    with SessionLocal() as db:
        job = db.get(AnalysisJob, job_id)
        if not job or job.status != "queued":
            return
        claimed = db.execute(update(AnalysisJob).where(AnalysisJob.id == job_id,
            AnalysisJob.status == "queued").values(status="running", started_at=_utcnow()))
        if claimed.rowcount != 1:
            db.rollback()
            return
        project = db.get(Project, job.project_id)
        if not project:
            job.status = "failed"
            job.stage = "failed"
            job.error = "Project no longer exists."
            job.finished_at = _utcnow()
            db.commit()
            return
        job.status = "running"
        job.stage = "extracting"
        job.started_at = _utcnow()
        job.progress_message = "Analyzing project evidence…"
        db.commit()
        events.publish()
        kind = job.kind
        payload = json.loads(job.payload_json or "{}")
        if payload.pop("refresh_documents", False):
            job.payload_json = json.dumps(payload)
            db.commit()
        project_id = project.id

    def progress_cb(stage: str, message: str) -> None:
        _update_progress(job_id, stage, message)

    try:
        with SessionLocal() as db:
            db.info["active_job_id"] = job_id
            db.info["job_progress"] = progress_cb
            project = db.get(Project, project_id)
            if not project:
                raise RuntimeError("Project no longer exists.")
            if kind in ("analyze_request", "reanalyze"):
                result = workspace.analyze_request(
                    db,
                    project,
                    str(payload.get("text", "")),
                    origin=str(payload.get("origin", "paste")),
                    progress_cb=progress_cb,
                )
            elif kind == "process_response":
                previous = next((row for row in project.responses
                    if json.loads(row.analysis_json or "{}").get("job_id") == job_id), None)
                if previous:
                    workspace.refresh_brief(db, project, progress_cb=progress_cb)
                    result = {"response_id": previous.id, "recovered": True}
                else:
                    result = workspace.process_response(
                        db, project, str(payload.get("text", "")), progress_cb=progress_cb,
                        source_metadata={"job_id": job_id})
            elif kind == "process_review":
                from app.routers import reviews
                from app.services import collaboration
                db.info["processing_client_review"] = True
                from app.collaboration_models import CollaborationReview
                submission = db.get(CollaborationReview, str(payload["review_id"]))
                if submission and submission.project_id == project.id and submission.status == "accepted":
                    # A restart may occur after acceptance commits but before the job is finalized.
                    result = reviews.public_review(submission)
                else:
                    result = reviews.decide(str(payload["review_id"]),
                        reviews.Decision(decision="accept", confirmed=True),
                        (project, collaboration.owner_actor(project, db), None), db)
                from fastapi.encoders import jsonable_encoder
                result = jsonable_encoder(result)
                db.info.pop("processing_client_review", None)
            elif kind == "generate_plan":
                from app.services import planning
                result = planning.generate(db, project, job_id, str(payload.get("phase", "")), progress_cb)
            elif kind == "refresh_brief":
                row = workspace.refresh_brief(
                    db, project, force=bool(payload.get("force")), progress_cb=progress_cb,
                )
                document = row.sections.get("suggested_document", row.sections)
                expected = workspace.brief_fingerprints(project, workspace.compose_brief(db, project))
                if not document.get("generated_document") or document.get("document_fact_hashes") != expected:
                    raise ai.AIUnavailable("The updated brief did not pass validation.")
                result = {"refreshed": True}
            else:
                raise ValueError(f"Unsupported job kind: {kind}")
    except RequestRejected as exc:
        elapsed = round(time.monotonic() - t0, 2)
        with _PROGRESS_LOCK:
            _JOB_PROGRESS.pop(job_id, None)
        log.info("Background job %s (%s) stopped at intake after %.2fs", job_id, kind, elapsed)
        with SessionLocal() as db:
            job = db.get(AnalysisJob, job_id)
            if job and job.status not in ("done", "failed"):
                job.status = "failed"
                job.stage = "rejected"
                job.progress_message = "Not a project request"
                job.error = str(exc)[:1000]
                job.finished_at = _utcnow()
                job.result_json = json.dumps({"elapsed_seconds": elapsed, "timings": trace.get()}, ensure_ascii=False)
                project = db.get(Project, job.project_id)
                if project:
                    # Intake rejection is not an AI failure; avoid a review warning.
                    project.analysis_state = "idle"
                    project.analysis_error = ""
                db.commit()
        events.publish()
        return
    except Exception as exc:  # noqa: BLE001
        elapsed = round(time.monotonic() - t0, 2)
        with _PROGRESS_LOCK:
            _JOB_PROGRESS.pop(job_id, None)
        from app.services.planning import StalePlan
        stale = isinstance(exc, StalePlan)
        log.warning("Background job %s (%s) stopped after %.2fs: %s", job_id, kind, elapsed, type(exc).__name__)
        with SessionLocal() as db:
            job = db.get(AnalysisJob, job_id)
            if job and job.status not in ("done", "failed"):
                from app.services.semantic_writes import StaleEvidence
                err = str(exc) if isinstance(exc, (StalePlan, StaleEvidence)) else (
                    "Processing could not complete safely. Your saved project is retained. Please retry.")
                job.status = "failed"
                job.stage = "superseded" if stale else "failed"
                job.progress_message = "Newer project evidence is available" if stale else "Analysis failed"
                job.error = err[:1000]
                job.finished_at = _utcnow()
                job.result_json = json.dumps({"elapsed_seconds": elapsed, "timings": trace.get(),
                                             "failure_type": type(exc).__name__}, ensure_ascii=False)
                project = db.get(Project, job.project_id)
                if project and kind != "generate_plan":
                    project.analysis_state = "failed"
                    project.analysis_error = err[:1000]
                db.commit()
                events.publish()
                if stale and project:
                    refresh_existing_plan(db, project, retry=int(payload.get("retry", 0)) + 1)
                elif kind == "generate_plan" and project and isinstance(exc, ai.AIUnavailable):
                    log.warning("Planner job %s fell back to confirmed-evidence synchronization", job_id)
                    from app.services import planning
                    planning.generate_evidence_plan(db, project, job.id)
                else:
                    if project and json.loads(job.payload_json or "{}").get("refresh_documents"):
                        refresh_documents(db, project)
                    # A failed document refresh must not leave the plan stale: the
                    # planner refreshes from the already committed evidence.
                    if project:
                        refresh_existing_plan(db, project)
        return

    elapsed = round(time.monotonic() - t0, 2)
    with _PROGRESS_LOCK:
        _JOB_PROGRESS.pop(job_id, None)
    with SessionLocal() as db:
        job = db.get(AnalysisJob, job_id)
        if not job:
            return
        if job.status == "failed":
            # Safety reaper already marked this job as stalled/failed.
            return
        result["elapsed_seconds"] = elapsed
        result["timings"] = trace.get()
        job.status = "done"
        job.stage = "done"
        job.progress_message = "Analysis complete"
        job.result_json = json.dumps(result, ensure_ascii=False)
        job.finished_at = _utcnow()
        project = db.get(Project, job.project_id)
        if project and project.analysis_state == "running":
            project.analysis_state = "done"
        db.commit()
        events.publish()
        if project:
            if json.loads(job.payload_json or "{}").get("refresh_documents"):
                refresh_documents(db, project)
            if kind in {"analyze_request", "reanalyze", "process_response", "process_review", "refresh_brief"}:
                refresh_existing_plan(db, project)


def refresh_documents(db: Session, project: Project) -> None:
    """Return committed edits promptly and coalesce document work while another job is active."""
    if not ai.is_configured() or not (project.snapshots or project.responses):
        workspace.refresh_brief(db, project)
        return
    draft = workspace.working_brief(db, project)
    draft.stale = True
    db.commit()
    active = get_active_job(db, project.id)
    if active and active.kind != "generate_plan":
        payload = json.loads(active.payload_json or "{}")
        payload["refresh_documents"] = True
        active.payload_json = json.dumps(payload)
        db.commit()
    else:
        enqueue_job(db, project, "refresh_brief", {})


def refresh_answer_outputs(db: Session, project: Project) -> None:
    """A committed answer updates the brief, then schedules the plan from the same evidence."""
    if ai.is_configured():
        refresh_documents(db, project)
    else:
        # The response pipeline already refreshed the brief inline in this mode.
        refresh_existing_plan(db, project)


def refresh_existing_plan(db: Session, project: Project, source: str = "evidence_verification", retry: int = 0) -> None:
    """Persist planning work from committed authority, without depending on an open page."""
    from app.services import planning
    state = planning.read(db, project)
    if state["applied_source_revision"] == state["source_revision"]:
        return
    if not ai.is_configured() or retry > 2 or (not state["source_labels"] and not state["tasks"]):
        planning.generate_evidence_plan(db, project)
        return
    latest = get_latest_job(db, project.id, planning=True)
    if latest and latest.status == "failed":
        attempted = json.loads(latest.payload_json or "{}").get("evidence_revision")
        if attempted == state["source_revision"] and not (latest.stage == "superseded" and retry):
            planning.generate_evidence_plan(db, project)
            return
    enqueue_job(db, project, "generate_plan", {"evidence_revision": state["source_revision"], "retry": retry})
