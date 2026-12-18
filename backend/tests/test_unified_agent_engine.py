"""One engine contract: registry prompts, agent-owned outputs, no legacy pipeline."""
from __future__ import annotations

import ast
import json
import pathlib

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.agents.graph import FEATURE_GRAPH
from app.agents.orchestrator import orchestrator
from app.agents.prompts import (
    PROMPT_REGISTRY, SYSTEM_PROMPTS, get_prompt, system_prompt_for,
)
from app.config import settings
from app.db import SessionLocal
from app.models import AgentRun
from app.services import ai, extraction


def _latest_run(project_id: str) -> AgentRun:
    with SessionLocal() as db:
        return db.scalars(
            select(AgentRun)
            .options(selectinload(AgentRun.steps))
            .where(AgentRun.project_id == project_id, AgentRun.intent.not_in(("refresh_brief", "plan_project")))
            .order_by(AgentRun.created_at.desc())
        ).first()


def test_every_registered_feature_has_a_prompt_and_summary():
    assert PROMPT_REGISTRY
    for key, prompt in PROMPT_REGISTRY.items():
        assert prompt.feature_key == key
        assert prompt.version
        assert prompt.role
        assert prompt.task
        assert prompt.summary().startswith(prompt.role)
        assert system_prompt_for(key).strip()


def test_feature_graph_and_prompt_registry_are_one_catalog():
    """Every feature maps to a registered prompt and a real execution owner."""
    assert set(FEATURE_GRAPH) == set(PROMPT_REGISTRY)
    assert set(SYSTEM_PROMPTS) <= set(PROMPT_REGISTRY)
    serial_pipeline = {"request_intake_validation"}
    for key, node in FEATURE_GRAPH.items():
        assert node.feature_key == key
        if key in serial_pipeline:
            assert node.agent_name == "RequestIntakePipeline"
        else:
            assert node.agent_name in orchestrator._registry, node.agent_name
        assert get_prompt(key).feature_key == key


def test_every_ai_call_resolves_the_registry_instead_of_a_literal():
    """Audit ai.py: no provider call may carry an inline system prompt."""
    source = pathlib.Path(ai.__file__).read_text()
    tree = ast.parse(source)
    calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_call_provider"
    ]
    assert calls
    for call in calls:
        first = call.args[0] if call.args else None
        if isinstance(first, ast.Call):
            assert isinstance(first.func, ast.Name) and first.func.id == "system_prompt_for"
        else:
            assert isinstance(first, ast.Name) and first.id == "SYSTEM_INSTRUCTION"


def test_serial_intake_call_resolves_the_registry_prompt():
    """The separate intake GenAI file must use the central prompt registry."""
    from app.agents import intake_pipeline

    source = pathlib.Path(intake_pipeline.__file__).read_text()
    tree = ast.parse(source)
    calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "_call_provider"
    ]
    assert calls
    for call in calls:
        first = call.args[0] if call.args else None
        assert isinstance(first, ast.Call)
        assert isinstance(first.func, ast.Name) and first.func.id == "system_prompt_for"


def test_ai_calls_resolve_their_registry_prompt(monkeypatch):
    captured: list[tuple[str, str]] = []

    def fake_call(system_prompt, user_prompt, schema_name, schema, max_tokens=None):
        captured.append((schema_name, system_prompt))
        if schema_name == "sharing_review":
            return {"approved": True, "feedback": "ok"}
        if schema_name == "question_reviews":
            return {"reviews": [], "added_questions": []}
        if schema_name == "unclear_requirements_review":
            return {"reviews": []}
        if schema_name == "flagged_review":
            return {"requirement_reviews": [], "question_reviews": []}
        return {"requirements": [], "question_updates": []}

    monkeypatch.setattr(ai, "_call_provider", fake_call)
    monkeypatch.setattr(ai, "is_configured", lambda: True)

    ai._extract_bundle("Build a website.")
    ai.review_questions([{"id": "1", "text": "Who supplies photos?"}], "Build a website.")
    ai.review_questions(
        [{"id": "1", "text": "Who supplies photos?"}], "Build a website.",
        feature_key="client_response_matching",
    )
    ai.review_unclear_requirements([], "Build a website.")
    ai.review_flagged_items([{"id": 0, "title": "Fast", "quote": "fast"}], [], "Build it fast.")
    ai.review_for_sharing("brief", "outgoing", {})

    expected = {
        "requirements": system_prompt_for("confirmed_requirements"),
        "question_reviews": {
            system_prompt_for("clarification_questions"),
            system_prompt_for("client_response_matching"),
        },
        "unclear_requirements_review": system_prompt_for("unclear_requirements"),
        "flagged_review": system_prompt_for("final_quality_review"),
        "sharing_review": system_prompt_for("brief_consistency_review"),
    }
    for schema_name, system_prompt in captured:
        wanted = expected[schema_name]
        if isinstance(wanted, set):
            assert system_prompt in wanted
        else:
            assert system_prompt == wanted


def test_production_analysis_skips_the_legacy_extraction_pipeline(client, monkeypatch):
    """The orchestrator is the only production entry point for AI analysis."""
    monkeypatch.setattr(settings, "ai_provider", "adaption")
    monkeypatch.setattr(settings, "adaption_api_key", "test-secret")
    monkeypatch.setattr(settings, "ai_enabled", True)
    monkeypatch.setattr(ai, "extract_requirements", lambda *a, **k: [
        {"title": "Website", "field": "feature", "category": "confirmed",
         "quote": "Build a website", "value": ""},
    ])
    monkeypatch.setattr(ai, "review_questions", lambda cands, *a, **k: {
        "reviews": [], "added_questions": [],
    })
    monkeypatch.setattr(
        extraction, "analyze",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("legacy pipeline called")),
    )

    r = client.post("/api/projects", json={"request_text": "Build a website."})
    assert r.status_code == 201
    assert _latest_run(r.json()["id"]).status == "completed"


def test_reply_flow_traces_every_agent_output_to_a_registry_prompt(client, monkeypatch):
    """A reply must go through conflict/scope/clarification agents, one prompt each."""
    monkeypatch.setattr(settings, "ai_provider", "adaption")
    monkeypatch.setattr(settings, "adaption_api_key", "test-secret")
    monkeypatch.setattr(settings, "ai_enabled", True)
    monkeypatch.setattr(ai, "extract_requirements", lambda source, *a, **k: (
        [
            {"title": "Website", "field": "feature", "category": "confirmed",
             "quote": "Build a website", "value": ""},
            {"title": "Budget", "field": "budget", "category": "confirmed",
             "quote": "budget is INR 40,000", "value": "INR 40,000"},
        ] if "Build a website" in source else [
            {"title": "Budget", "field": "budget", "category": "confirmed",
             "quote": "Our budget is now 35,000", "value": "35,000"},
            {"title": "Online checkout", "field": "feature", "category": "confirmed",
             "quote": "Include online checkout", "value": ""},
        ]
    ))
    monkeypatch.setattr(ai, "review_questions", lambda cands, *a, **k: {
        "reviews": [], "added_questions": [],
    })

    created = client.post("/api/projects", json={
        "request_text": "Build a website. Our budget is INR 40,000.",
    }).json()
    pid = created["id"]
    assert client.post(f"/api/projects/{pid}/brief/approve", json={"note": "ok"}).status_code == 201
    totals_before = client.get(f"/api/projects/{pid}").json()["totals"]

    r = client.post(f"/api/projects/{pid}/responses", json={
        "text": "Our budget is now 35,000. Include online checkout.",
    })
    assert r.status_code == 201
    after = client.get(f"/api/projects/{pid}").json()
    run = _latest_run(pid)
    steps = sorted(run.steps, key=lambda s: s.seq)
    names = [s.agent_name for s in steps]
    assert "ConflictResolutionAgent" in names
    assert "ScopeManagementAgent" in names
    assert "ClarificationAgent" in names
    for step in steps:
        output = json.loads(step.output_json or "{}")
        assert output["feature_key"] in PROMPT_REGISTRY, output["feature_key"]
    assert after["totals"] == totals_before  # pending scope never leaks into costs
    assert any(c["status"] == "open" for c in after["conflicts"])
    assert any(s["decision"] == "pending" for s in after["scope_changes"])


def test_clarification_agent_review_rewrites_the_workspace_question(client, monkeypatch):
    """Validated agent output populates the existing Clarification UI directly."""
    monkeypatch.setattr(settings, "ai_provider", "adaption")
    monkeypatch.setattr(settings, "adaption_api_key", "test-secret")
    monkeypatch.setattr(settings, "ai_enabled", True)
    monkeypatch.setattr(ai, "extract_requirements", lambda *a, **k: [
        {"title": "Website", "field": "feature", "category": "confirmed",
         "quote": "Build a website", "value": ""},
    ])
    monkeypatch.setattr(ai, "review_questions", lambda cands, *a, **k: {
        "reviews": [
            {
                "id": c["id"], "decision": "rewrite", "priority": 5,
                "reason": "Make the decision concrete.",
                "rewritten_text": "What exact pages should the website launch with?",
            }
            for c in cands
        ],
        "added_questions": [],
    })

    r = client.post("/api/projects", json={"request_text": "Build a website."})
    assert r.status_code == 201
    p = r.json()
    assert "What exact pages should the website launch with?" in [q["text"] for q in p["questions"]]
    run = _latest_run(p["id"])
    step = next(s for s in run.steps if s.agent_name == "ClarificationAgent")
    output = json.loads(step.output_json or "{}")
    assert output["feature_key"] == "clarification_questions"
    assert output["data"]["question_review"]["review_status"] == "ok"
