"""Fence model results against the authority they actually read, without locking during inference."""
from sqlalchemy import select
from app.agents.graph import compute_input_hash
from app.models import AnalysisJob, ClientResponse, Project, RequestSnapshot
from app.services import collaboration, version_control


class StaleEvidence(ValueError):
    """The model's input is no longer the current authoritative project."""


def _write_state(db, project_id):
    state = version_control.snapshot(db.connection(), project_id)
    # Intake and replies neither read nor write implementation work. A concurrent
    # plan refresh must not invalidate a response built from unchanged evidence.
    for section in ("planning", "plan_tasks", "plan_phases", "plan_deliverables"):
        state.pop(section, None)
    for model, key in ((RequestSnapshot, "request_evidence"), (ClientResponse, "reply_evidence")):
        state[key] = [tuple(row) for row in db.execute(select(model.id, model.seq, model.text)
                                                        .where(model.project_id == project_id)
                                                        .order_by(model.seq, model.id))]
    identity = db.execute(
        select(Project.name, Project.client_name).where(Project.id == project_id)
    ).one()
    state["write_guard"] = {"name": identity.name, "client_name": identity.client_name}
    return state


def prepare(db, project):
    pid = project.id
    expected = compute_input_hash(_write_state(db, pid))
    job_id = db.info.get("active_job_id")
    def validate(session):
        collaboration.write_lock(session, pid)
        job = session.scalar(select(AnalysisJob).where(AnalysisJob.id == job_id)
                             .execution_options(populate_existing=True)) if job_id else None
        current = compute_input_hash(_write_state(session, pid))
        if current != expected or (job_id and (not job or job.status != "running")):
            session.rollback()
            raise StaleEvidence("The project changed or this operation was interrupted. Review the latest state and retry.")
    db.info["semantic_write_guard"] = validate
