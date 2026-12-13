"""Background job runner and lifecycle management for long-running AI analysis."""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.models import AnalysisJob, Project
from app.services import ai, workspace
from app.services.intake import RequestRejected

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
    log.info("Marked %d interrupted background job(s) as failed on startup", len(rows))


def get_active_job(db: Session, project_id: str) -> AnalysisJob | None:
    reconcile_stalled_jobs(db, project_id)
    return db.scalars(
        select(AnalysisJob)
        .where(AnalysisJob.project_id == project_id, AnalysisJob.status.in_(ACTIVE_STATUSES))
        .order_by(AnalysisJob.created_at.desc())
    ).first()


def get_latest_job(db: Session, project_id: str) -> AnalysisJob | None:
    return db.scalars(
        select(AnalysisJob)
        .where(AnalysisJob.project_id == project_id)
        .order_by(AnalysisJob.created_at.desc())
    ).first()


def enqueue_job(db: Session, project: Project, kind: str, payload: dict) -> tuple[AnalysisJob, bool]:
    """Queue a background job unless one is already active for this project."""
    existing = get_active_job(db, project.id)
    if existing is not None:
        return existing, False

    model_label = ai.model_name() if ai.is_configured() else "rules-engine"
    job = AnalysisJob(
        project_id=project.id,
        kind=kind,
        status="queued",
        stage="queued",
        progress_message=f"Queued for analysis ({model_label})…",
        payload_json=json.dumps(payload, ensure_ascii=False),
    )
    project.analysis_state = "running"
    project.analysis_error = ""
    db.add(job)
    db.commit()
    db.refresh(job)

    thread = threading.Thread(target=_run_job, args=(job.id,), daemon=True, name=f"briefready-job-{job.id[:8]}")
    thread.start()
    return job, True


def _update_progress(job_id: str, stage: str, message: str) -> None:
    with _PROGRESS_LOCK:
        _JOB_PROGRESS[job_id] = (stage, message[:300])


def _run_job(job_id: str) -> None:
    t0 = time.monotonic()
    with SessionLocal() as db:
        job = db.get(AnalysisJob, job_id)
        if not job or job.status in ("done", "failed"):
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
        model_label = ai.model_name() if ai.is_configured() else "rules-engine"
        job.progress_message = f"Analysing with {model_label}…"
        db.commit()
        kind = job.kind
        payload = json.loads(job.payload_json or "{}")
        project_id = project.id

    def progress_cb(stage: str, message: str) -> None:
        _update_progress(job_id, stage, message)

    try:
        with SessionLocal() as db:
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
                result = workspace.process_response(
                    db,
                    project,
                    str(payload.get("text", "")),
                    progress_cb=progress_cb,
                )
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
                job.result_json = json.dumps({"elapsed_seconds": elapsed}, ensure_ascii=False)
                project = db.get(Project, job.project_id)
                if project:
                    # Intake rejection is not an AI failure; avoid a review warning.
                    project.analysis_state = "idle"
                    project.analysis_error = ""
                db.commit()
        return
    except Exception as exc:  # noqa: BLE001
        elapsed = round(time.monotonic() - t0, 2)
        with _PROGRESS_LOCK:
            _JOB_PROGRESS.pop(job_id, None)
        log.exception("Background job %s (%s) failed after %.2fs", job_id, kind, elapsed)
        with SessionLocal() as db:
            job = db.get(AnalysisJob, job_id)
            if job and job.status not in ("done", "failed"):
                err = str(exc).strip() or "Analysis failed unexpectedly."
                job.status = "failed"
                job.stage = "failed"
                job.progress_message = "Analysis failed"
                job.error = err[:1000]
                job.finished_at = _utcnow()
                job.result_json = json.dumps({"elapsed_seconds": elapsed}, ensure_ascii=False)
                project = db.get(Project, job.project_id)
                if project:
                    project.analysis_state = "failed"
                    project.analysis_error = err[:1000]
                db.commit()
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
        job.status = "done"
        job.stage = "done"
        job.progress_message = "Analysis complete"
        job.result_json = json.dumps(result, ensure_ascii=False)
        job.finished_at = _utcnow()
        project = db.get(Project, job.project_id)
        if project and project.analysis_state == "running":
            project.analysis_state = "done"
        db.commit()
