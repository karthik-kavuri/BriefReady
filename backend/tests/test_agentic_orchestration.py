"""Genuine agentic orchestration tests: dynamic routing, tools, SSE, isolation, fallback."""
import json
import httpx
import pytest

from app.agents.base import AgentContext, AgentIntent, AgentResult, BaseAgent, OrchestratorState, build_context
from app.agents.orchestrator import AgentOrchestrator
from app.config import settings
from app.db import SessionLocal
from app.models import Project
from app.services import ai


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


def test_orchestrator_runs_end_to_end_persists_steps_and_streams_sse(client, monkeypatch):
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
            {"reviews": [], "added_questions": []}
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
    run = p["latest_agent_run"]
    assert run is not None
    assert run["status"] == "completed"
    assert run["llm_calls"] == 2  # extraction + feature-specific question review
    step_names = [s["agent_name"] for s in run["steps"]]
    assert "RequirementExtractionAgent" in step_names
    assert "EvidenceVerificationAgent" in step_names
    assert "ClarificationAgent" in step_names
    assert "QualityReviewAgent" in step_names

    # Optimize invokes deterministic Knapsack via BudgetIntelligenceAgent
    opt = client.post(f"/api/projects/{pid}/optimize")
    assert opt.status_code == 200
    assert opt.json()["agent_run"]["intent"] == "optimize_budget"
    assert opt.json()["agent_run"]["steps"][0]["tool_calls"] == ["knapsack.optimize"]

    # SSE stream replays real events
    sse = client.get(f"/api/projects/{pid}/agent-runs/stream?once=true")
    assert sse.status_code == 200
    assert "text/event-stream" in sse.headers["content-type"]
    events = [
        json.loads(line[6:]) for line in sse.text.splitlines() if line.startswith("data: ")
    ]
    assert any(e["event_type"] == "run_completed" for e in events)


def test_agent_fallback_recorded_and_session_isolation_enforced(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "adaption")
    monkeypatch.setattr(settings, "adaption_api_key", "test-secret")
    monkeypatch.setattr(settings, "adaption_model", "glm-5.3-flash")
    monkeypatch.setattr(settings, "adaption_fallback_model", "gemma-4-26b-a4b-it")
    monkeypatch.setattr(settings, "ai_enabled", True)
    original_client = httpx.Client

    def handle(request):
        model = json.loads(request.content)["model"]
        if model == "glm-5.3-flash":
            raise httpx.ReadTimeout("primary timeout")
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
            "content": json.dumps({"requirements": [], "question_updates": []}),
        }}]})

    monkeypatch.setattr(ai.httpx, "Client", lambda **kw: original_client(
        transport=httpx.MockTransport(handle), **kw,
    ))

    r = client.post("/api/projects", json={"request_text": "Build a simple website."})
    assert r.status_code == 201
    p = r.json()
    assert p["latest_agent_run"]["fallback_count"] == 2  # extraction + question review
    ext_step = next(s for s in p["latest_agent_run"]["steps"] if s["agent_name"] == "RequirementExtractionAgent")
    assert ext_step["fallback_used"] is True
    assert ext_step["model_used"] == "gemma-4-26b-a4b-it"
    q_step = next(s for s in p["latest_agent_run"]["steps"] if s["agent_name"] == "ClarificationAgent")
    assert q_step["fallback_used"] is True

    # Session isolation on context builder
    with SessionLocal() as db:
        proj = db.get(Project, p["id"])
        with pytest.raises(PermissionError):
            build_context(db, proj, "other-session-id", AgentIntent.ANALYZE_REQUEST)

    # Session isolation on HTTP endpoint (fresh TestClient has different session cookie)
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
