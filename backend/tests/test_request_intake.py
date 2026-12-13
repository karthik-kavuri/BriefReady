"""Request-intake gate: reject greetings and topics with no analysable work."""
from __future__ import annotations

from app.agents.base import AgentContext, AgentIntent, OrchestratorState
from app.agents.specialists import RequestIntakeAgent
from app.services import ai, intake

AMBIGUOUS_PROSE = (
    "Hello, I hope the week is going well and that you are having a good time "
    "with everything so far."
)


def _projects(client):
    return client.get("/api/projects").json()["projects"]


def test_deterministic_gate_classifies_obvious_cases():
    assert intake.assess("hello how").status == intake.INVALID
    assert intake.assess("a bakery").status == intake.INSUFFICIENT
    assert intake.assess("Build a website.").status == intake.VALID
    # Terse but real instructions still count as project work.
    assert intake.assess("Launch Monday").status == intake.VALID
    assert intake.assess("Delivery deadline: January 15, 2027").status == intake.VALID
    assert intake.assess("We need something for the team, details to follow later").confidence == "uncertain"


def test_invalid_request_is_rejected_without_creating_a_project(client):
    before = {p["id"] for p in _projects(client)}
    r = client.post("/api/projects", json={"request_text": "hello how"})
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert "greeting" in detail.lower()
    assert "Describe what you want built" in detail
    assert {p["id"] for p in _projects(client)} == before


def test_topic_without_work_is_rejected(client):
    r = client.post("/api/projects", json={"request_text": "a bakery"})
    assert r.status_code == 422
    assert "analysed" in r.json()["detail"]


def test_terse_valid_request_still_analyses(client):
    r = client.post("/api/projects", json={"request_text": "Build a site."})
    assert r.status_code == 201
    assert r.json()["requirements"]


def test_editing_to_an_invalid_request_preserves_the_previous_brief(client):
    project = client.post(
        "/api/projects", json={"request_text": "Build a bakery website."}
    ).json()
    pid = project["id"]
    before = client.get(f"/api/projects/{pid}").json()

    r = client.post(f"/api/projects/{pid}/request", json={"text": "hello how"})
    assert r.status_code == 422
    assert "greeting" in r.json()["detail"].lower()

    after = client.get(f"/api/projects/{pid}").json()
    assert after["request"]["text"] == "Build a bakery website."
    assert {x["id"] for x in after["requirements"]} == {
        x["id"] for x in before["requirements"]
    }
    assert after["totals"] == before["totals"]


def test_model_gate_rejects_ambiguous_prose(client, monkeypatch):
    monkeypatch.setattr(ai, "is_configured", lambda: True)
    calls: list[str] = []

    def classify(text: str) -> dict:
        calls.append(text)
        return {
            "classification": "invalid",
            "reason": "This is a social message, not a project request.",
            "suggestion": "Describe the work you need and any deadline.",
        }

    monkeypatch.setattr(ai, "classify_request", classify)
    r = client.post("/api/projects", json={"request_text": AMBIGUOUS_PROSE})
    assert r.status_code == 422
    assert "social message" in r.json()["detail"]
    assert calls == [AMBIGUOUS_PROSE]


def test_agent_rejects_model_classification(monkeypatch):
    monkeypatch.setattr(ai, "is_configured", lambda: True)
    monkeypatch.setattr(
        ai, "classify_request",
        lambda text: {
            "classification": "insufficient",
            "reason": "There is no work to analyse yet.",
            "suggestion": "Name the pages or features you need.",
        },
    )
    ctx = AgentContext(
        project_id="p", session_id="s", intent=AgentIntent.ANALYZE_REQUEST,
        user_input=AMBIGUOUS_PROSE, use_ai=True,
    )
    state = OrchestratorState(run_id="r")
    result = RequestIntakeAgent().execute(None, ctx, state)
    assert state.intake_plan["outcome"] == "rejected"
    assert state.intake_plan["classification"] == "insufficient"
    assert result.llm_calls == 1


def test_agent_keeps_plausible_request_when_model_is_unavailable(monkeypatch):
    monkeypatch.setattr(ai, "is_configured", lambda: True)

    def unavailable(text: str) -> dict:
        raise ai.AIUnavailable("provider down")

    monkeypatch.setattr(ai, "classify_request", unavailable)
    ctx = AgentContext(
        project_id="p", session_id="s", intent=AgentIntent.ANALYZE_REQUEST,
        user_input=AMBIGUOUS_PROSE, use_ai=True,
    )
    state = OrchestratorState(run_id="r")
    result = RequestIntakeAgent().execute(None, ctx, state)
    assert state.intake_plan["outcome"] == "accepted"
    assert result.fallback_used
    assert "provider down" in result.fallback_reason
