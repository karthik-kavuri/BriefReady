"""Background job execution, deduplication, slow responses, and safety limits."""
import json
import time
from datetime import datetime, timedelta, timezone

import httpx

from app.config import settings
from app.db import SessionLocal
from app.models import AnalysisJob, Project
from app.services import ai, jobs


def _poll_until_done(client, project_id: str, job_id: str, timeout: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        r = client.get(f"/api/projects/{project_id}/jobs/{job_id}")
        assert r.status_code == 200
        data = r.json()
        if data["job"]["status"] in ("done", "failed"):
            return data
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s")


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

    created = client.post("/api/projects?async=true", json={
        "request_text": "Build a conference website delivered by Feb 5.",
    })
    assert created.status_code == 202
    body = created.json()
    pid = body["id"]
    job_id = body["job"]["id"]
    assert body["analysis_state"] == "running"

    # A second reanalyze or request call while running must NOT spawn a duplicate job.
    dup = client.post(f"/api/projects/{pid}/reanalyze?async=true")
    assert dup.status_code == 202
    assert dup.json()["job"]["id"] == job_id

    finished = _poll_until_done(client, pid, job_id)
    assert finished["job"]["status"] == "done"
    assert finished["project"]["analysis_state"] == "done"
    assert finished["project"]["analysis_model"] == "glm-5.3-flash"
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
    job_id = created.json()["job"]["id"]

    finished = _poll_until_done(client, pid, job_id, timeout=5.0)
    assert finished["job"]["status"] == "done"
    assert finished["job"]["result"]["elapsed_seconds"] >= 0.3
    assert finished["project"]["analysis_state"] == "done"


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

    res = client.get(f"/api/projects/{pid}/jobs/{jid}")
    assert res.status_code == 200
    data = res.json()
    assert data["job"]["status"] == "failed"
    assert "safety limit" in data["job"]["error"]
    assert data["project"]["analysis_state"] == "failed"
    assert "safety limit" in data["project"]["analysis_error"]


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

    res = client.get(f"/api/projects/{pid}/jobs/{jid}")
    assert res.status_code == 200
    assert res.json()["job"]["status"] == "failed"
    assert "server restart" in res.json()["job"]["error"]
