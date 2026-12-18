"""Background job execution, deduplication, slow responses, and safety limits.

The engine still runs long analyses in the background, but job/agent activity is
internal: no project payload or HTTP endpoint exposes it.
"""
import json
import time
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import AnalysisJob, Project
from app.services import ai, jobs


def _latest_job(project_id: str) -> AnalysisJob | None:
    with SessionLocal() as db:
        return db.scalars(
            select(AnalysisJob)
            .where(AnalysisJob.project_id == project_id, AnalysisJob.kind != "generate_plan")
            .order_by(AnalysisJob.created_at.desc())
        ).first()


def _poll_until_done(project_id: str, timeout: float = 5.0) -> tuple[str, str, dict]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = _latest_job(project_id)
        if job and job.status in ("done", "failed"):
            return job.status, job.error or "", json.loads(job.result_json or "{}")
        time.sleep(0.05)
    raise AssertionError(f"Job for {project_id} did not finish within {timeout}s")


def test_async_create_and_deduplicate_in_progress_job(client, monkeypatch):
    monkeypatch.setattr(ai, "is_configured", lambda: True)
    monkeypatch.setattr(settings, "ai_provider", "adaption")
    monkeypatch.setattr(settings, "adaption_api_key", "test-secret")
    monkeypatch.setattr(settings, "adaption_model", "glm-5.3-flash")
    monkeypatch.setattr(settings, "adaption_fallback_model", "")

    calls = 0

    def slow_extract(text, context=""):
        nonlocal calls
        calls += 1
        time.sleep(0.25)
        return [
            {"title": "Conference website", "field": "feature", "category": "confirmed", "quote": "conference website"},
            {"title": "Delivery deadline", "field": "deadline", "category": "confirmed", "value": "Feb 5", "quote": "delivered by Feb 5"},
        ], "glm-5.3-flash", ""

    monkeypatch.setattr(ai, "extract_with_backup", slow_extract)
    monkeypatch.setattr(ai, "review_unclear_requirements", lambda *a, **kw: [])
    monkeypatch.setattr(ai, "review_questions", lambda *a, **kw: {"reviews": []})

    def unavailable_provider(*args, **kwargs):
        raise ai.AIUnavailable("Provider disabled in this queue-deduplication test")

    monkeypatch.setattr(ai, "_call_provider", unavailable_provider)

    created = client.post("/api/projects?async=true", json={
        "request_text": "Build a conference website delivered by Feb 5.",
    })
    assert created.status_code == 202
    body = created.json()
    pid = body["id"]
    assert "job" not in body
    assert "analysis_state" not in body
    assert _latest_job(pid) is not None

    # A second reanalyze while running must NOT spawn a duplicate job.
    dup = client.post(f"/api/projects/{pid}/reanalyze?async=true")
    assert dup.status_code == 202
    assert "job" not in dup.json()
    with SessionLocal() as db:
        active = db.scalars(
            select(AnalysisJob).where(
                AnalysisJob.project_id == pid,
                AnalysisJob.status.in_(("queued", "running")),
            )
        ).all()
    assert len(active) == 1

    status, _error, _result = _poll_until_done(pid)
    assert status == "done"
    with SessionLocal() as db:
        assert db.get(Project, pid).analysis_state == "done"
    assert calls == 1


def test_slow_ai_response_completes_without_timeout_or_500(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "adaption")
    monkeypatch.setattr(settings, "adaption_api_key", "test-secret")
    monkeypatch.setattr(settings, "adaption_model", "glm-5.3-flash")
    monkeypatch.setattr(settings, "adaption_fallback_model", "")
    monkeypatch.setattr(settings, "adaption_timeout_seconds", 10.0)

    original_client = httpx.Client

    def slow_transport(request):
        time.sleep(0.35)
        payload = json.loads(request.content)
        schema_name = payload["response_format"]["json_schema"]["name"]
        if schema_name == "requirements":
            content = json.dumps({"requirements": [
                {"title": "Portfolio website", "field": "feature", "category": "confirmed",
                 "value": "", "quote": "Build a portfolio website", "explanation": "Client wants a portfolio site.",
                 "intent": "include", "phase": "", "condition": ""},
            ]})
        else:
            content = json.dumps({"reviews": [], "added_questions": []})
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": content}}]})

    monkeypatch.setattr(ai.httpx, "Client", lambda **kw: original_client(
        transport=httpx.MockTransport(slow_transport), **kw,
    ))

    created = client.post("/api/projects?async=true", json={
        "request_text": "Build a portfolio website.",
    })
    assert created.status_code == 202
    pid = created.json()["id"]

    status, _error, result = _poll_until_done(pid, timeout=5.0)
    assert status == "done"
    assert result["elapsed_seconds"] >= 0.3
    with SessionLocal() as db:
        assert db.get(Project, pid).analysis_state == "done"


def test_stalled_job_fails_with_clear_error_on_safety_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "analysis_job_timeout_seconds", 5.0)
    proj = client.post("/api/projects", json={"name": "Stalled test"}).json()
    pid = proj["id"]

    with SessionLocal() as db:
        p = db.get(Project, pid)
        p.analysis_state = "running"
        old_time = datetime.now(timezone.utc) - timedelta(seconds=30)
        job = AnalysisJob(
            project_id=pid,
            kind="analyze_request",
            status="running",
            stage="extracting",
            progress_message="Analysing…",
            started_at=old_time,
            created_at=old_time,
        )
        db.add(job)
        db.commit()
        jid = job.id

    with SessionLocal() as db:
        jobs.reconcile_stalled_jobs(db, pid)
        job = db.get(AnalysisJob, jid)
        assert job.status == "failed"
        assert "safety limit" in (job.error or "")
        assert db.get(Project, pid).analysis_state == "failed"
        assert "safety limit" in (db.get(Project, pid).analysis_error or "")

    # No job activity route is exposed.
    assert client.get(f"/api/projects/{pid}/jobs/{jid}").status_code == 404


def test_interrupted_jobs_marked_failed_on_startup(client):
    proj = client.post("/api/projects", json={"name": "Interrupted test"}).json()
    pid = proj["id"]
    with SessionLocal() as db:
        p = db.get(Project, pid)
        p.analysis_state = "running"
        job = AnalysisJob(
            project_id=pid,
            kind="analyze_request",
            status="running",
            stage="extracting",
            progress_message="Analysing…",
        )
        db.add(job)
        db.commit()
        jid = job.id

    with SessionLocal() as db:
        jobs.fail_interrupted_jobs_on_startup(db)
        job = db.get(AnalysisJob, jid)
        assert job.status == "failed"
        assert "server restart" in (job.error or "")
