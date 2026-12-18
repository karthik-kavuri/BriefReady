"""Genuine agentic orchestration tests: dynamic routing, tools, persistence, isolation, fallback."""
import json
import httpx
import pytest

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.agents.base import AgentContext, AgentIntent, AgentResult, BaseAgent, OrchestratorState, build_context
from app.agents.orchestrator import AgentOrchestrator
from app.config import settings
from app.db import SessionLocal
from app.models import AgentRun, Project
from app.services import ai


def _latest_run(project_id: str) -> AgentRun:
    with SessionLocal() as db:
        return db.scalars(
            select(AgentRun)
            .options(selectinload(AgentRun.steps))
            .where(AgentRun.project_id == project_id, AgentRun.intent.not_in(("refresh_brief", "plan_project")))
            .order_by(AgentRun.created_at.desc())
        ).first()


def test_dynamic_agent_selection_by_intent():
    orch = AgentOrchestrator()
    req_ctx = AgentContext(project_id="p1", session_id="s1", intent=AgentIntent.ANALYZE_REQUEST)
    rep_ctx = AgentContext(project_id="p1", session_id="s1", intent=AgentIntent.PROCESS_REPLY)
    opt_ctx = AgentContext(project_id="p1", session_id="s1", intent=AgentIntent.OPTIMIZE_BUDGET)
    cmp_ctx = AgentContext(project_id="p1", session_id="s1", intent=AgentIntent.COMPARE_VERSIONS)
    shr_ctx = AgentContext(project_id="p1", session_id="s1", intent=AgentIntent.REVIEW_SHARE)

    req_agents = [a for stage in orch.plan_stages(req_ctx) for a in stage]
    rep_agents = [a for stage in orch.plan_stages(rep_ctx) for a in stage]
    opt_agents = [a for stage in orch.plan_stages(opt_ctx) for a in stage]
    cmp_agents = [a for stage in orch.plan_stages(cmp_ctx) for a in stage]
    shr_agents = [a for stage in orch.plan_stages(shr_ctx) for a in stage]

    assert "ConflictResolutionAgent" not in req_agents
    assert "ConflictResolutionAgent" in rep_agents and "ScopeManagementAgent" in rep_agents
    assert opt_agents == ["BudgetIntelligenceAgent", "QualityReviewAgent"]
    assert cmp_agents == ["BriefGenerationAgent", "QualityReviewAgent"]
    assert shr_agents == ["QualityReviewAgent"]


def test_orchestrator_runs_end_to_end_persists_steps_and_hides_activity_api(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "adaption")
    monkeypatch.setattr(settings, "adaption_api_key", "test-secret")
    monkeypatch.setattr(settings, "adaption_model", "glm-5.3-flash")
    monkeypatch.setattr(settings, "adaption_fallback_model", "")
    monkeypatch.setattr(settings, "ai_enabled", True)
    original_client = httpx.Client

    def handle(request):
        payload = json.loads(request.content)
        schema_name = payload["response_format"]["json_schema"]["name"]
        content = (
            {"classification": "valid", "reason": "Project request.", "suggestion": ""}
            if schema_name == "request_intake"
            else {"reviews": [], "added_questions": []}
            if schema_name == "question_reviews"
            else {
                "requirements": [
                    {"title": "Bakery website", "field": "feature", "category": "confirmed",
                     "value": "", "quote": "Build a bakery website", "explanation": "Bakery site.",
                     "intent": "include", "phase": "", "condition": ""},
                    {"title": "Client budget", "field": "budget", "category": "confirmed",
                     "value": "INR 20,000", "quote": "budget is INR 20,000", "explanation": "Budget.",
                     "intent": "include", "phase": "", "condition": ""},
                ],
                "question_updates": [],
            }
        )
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
            "content": json.dumps(content),
        }}]})

    monkeypatch.setattr(ai.httpx, "Client", lambda **kw: original_client(
        transport=httpx.MockTransport(handle), **kw,
    ))

    r = client.post("/api/projects", json={"request_text": "Build a bakery website. Our budget is INR 20,000."})
    assert r.status_code == 201
    p = r.json()
    pid = p["id"]
    # Agent activity is persisted internally but never appended to the API payload.
    assert "latest_agent_run" not in p
    assert "diagnostic" not in p
    assert "active_job" not in p and "latest_job" not in p

    run = _latest_run(pid)
    assert run is not None
    assert run.status == "completed"
    assert run.llm_calls == 2  # extraction + feature-specific question review
    step_names = [s.agent_name for s in run.steps]
    assert "RequirementExtractionAgent" in step_names
    assert "EvidenceVerificationAgent" in step_names
    assert "ClarificationAgent" in step_names
    assert "QualityReviewAgent" in step_names

    # Optimize invokes deterministic Knapsack via BudgetIntelligenceAgent,
    # and does not return its run trace.
    opt = client.post(f"/api/projects/{pid}/optimize")
    assert opt.status_code == 200
    assert "agent_run" not in opt.json()
    run = _latest_run(pid)
    assert run.intent == "optimize_budget"
    first_step = sorted(run.steps, key=lambda s: s.seq)[0]
    assert json.loads(first_step.output_json)["tool_calls"] == ["knapsack.optimize"]

    # The former observability endpoints are not part of the product surface.
    assert client.get(f"/api/projects/{pid}/agent-runs").status_code == 404
    assert client.get(f"/api/projects/{pid}/agent-runs/stream?once=true").status_code == 404


def test_agent_fallback_recorded_and_session_isolation_enforced(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "adaption")
    monkeypatch.setattr(settings, "adaption_api_key", "test-secret")
    monkeypatch.setattr(settings, "adaption_model", "glm-5.3-flash")
    monkeypatch.setattr(settings, "adaption_fallback_model", "gemma-4-26b-a4b-it")
    monkeypatch.setattr(settings, "ai_enabled", True)
    original_client = httpx.Client

    def handle(request):
        payload = json.loads(request.content)
        model = payload["model"]
        if model == "glm-5.3-flash":
            raise httpx.ReadTimeout("primary timeout")
        content = (
            {"classification": "valid", "reason": "Project request.", "suggestion": ""}
            if payload["response_format"]["json_schema"]["name"] == "request_intake"
            else {"requirements": [], "question_updates": []}
        )
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
            "content": json.dumps(content),
        }}]})

    monkeypatch.setattr(ai.httpx, "Client", lambda **kw: original_client(
        transport=httpx.MockTransport(handle), **kw,
    ))

    r = client.post("/api/projects", json={"request_text": "Build a simple website."})
    assert r.status_code == 201
    p = r.json()
    run = _latest_run(p["id"])
    assert run.fallback_count == 2  # extraction + question review
    ext_step = next(s for s in run.steps if s.agent_name == "RequirementExtractionAgent")
    assert ext_step.fallback_used is True
    assert ext_step.model_used == "gemma-4-26b-a4b-it"
    q_step = next(s for s in run.steps if s.agent_name == "ClarificationAgent")
    assert q_step.fallback_used is True

    # Session isolation on context builder
    with SessionLocal() as db:
        proj = db.get(Project, p["id"])
        with pytest.raises(PermissionError):
            build_context(db, proj, "other-session-id", AgentIntent.ANALYZE_REQUEST)

    # The activity endpoints are gone for every session, including this owner.
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as other_client:
        assert other_client.get(f"/api/projects/{p['id']}/agent-runs").status_code == 404
        assert other_client.get(f"/api/projects/{p['id']}/agent-runs/stream?once=true").status_code == 404


def test_custom_agent_registration_extensibility():
    class CustomAuditAgent(BaseAgent):
        name = "CustomAuditAgent"
        role = "Custom audit"

        def execute(self, db, ctx: AgentContext, state: OrchestratorState) -> AgentResult:
            return AgentResult(agent_name=self.name, role=self.role, summary="Audited.")

    orch = AgentOrchestrator()
    orch.register(CustomAuditAgent())
    assert "CustomAuditAgent" in orch._registry
