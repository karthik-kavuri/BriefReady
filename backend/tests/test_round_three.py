"""Targeted regressions for scoped planning and project-currency accounting."""
import json

import pytest
from sqlalchemy import select

from app.agents.project_planner import Plan, merge_plan
from app.db import SessionLocal
from app.models import AnalysisJob, Project, Question, Requirement, ScopeChange
from app.planning_models import PlanRevision
from app.services import currency
from app.services import jobs, planning, planning_evidence
from app.services.planning import read
from app.agents.graph import compute_input_hash


def task(key, source, **updates):
    return {
        "id": key, "title": f"Implement {key}", "description": f"Integrate and test {key}.",
        "phase_id": "site", "deliverable_id": f"deliver-{key}", "priority": "high",
        "source_ids": [source], "dependencies": [], "steps": [], **updates,
    }


def proposed(*tasks):
    return Plan.model_validate({
        "phases": [{"id": "site", "title": "Build client website"}],
        "deliverables": [{"id": row["deliverable_id"], "title": row["title"], "source_ids": row["source_ids"]}
                         for row in tasks],
        "tasks": tasks,
    })


def test_plan_merge_preserves_completed_work_and_archives_removed_scope():
    completed = task("catalogue", "accepted", done=True, manual=True)
    removed = task("checkout", "removed", done=True, dependencies=["catalogue"])
    previous = proposed(completed, removed)
    context = {"existing": previous.model_dump(), "sources": {"accepted": {}, "new": {}}, "target": ["new"]}
    next_plan = merge_plan(context, proposed(task("event-list", "new", dependencies=["catalogue"])))
    assert next_plan.tasks[0] == previous.tasks[0]
    assert next_plan.tasks[1].archived and next_plan.tasks[1].done
    assert next_plan.tasks[2].dependencies == ["catalogue"]
    with pytest.raises(ValueError, match="absent from confirmed sources"):
        merge_plan(context, proposed(task("checkout", "removed")))


def test_plan_synchronizes_confirmed_evidence_without_ai_and_blocks_linked_questions(client, monkeypatch):
    monkeypatch.setattr("app.services.jobs.ai.is_configured", lambda: False)
    pid = client.post("/api/projects", json={"name": "Automatic planner"}).json()["id"]
    with SessionLocal() as db:
        project = db.get(Project, pid)
        first = Requirement(project_id=pid, title="Product catalogue", field="feature",
                            category="confirmed", value="List products and prices.",
                            quote="List products and prices.")
        next_requirement = Requirement(project_id=pid, title="Product copy", field="feature",
                                       category="confirmed", value="The client supplies product copy.",
                                       quote="We supply product copy.")
        db.add_all([first, next_requirement])
        db.flush()
        question = Question(project_id=pid, requirement_id=next_requirement.id,
                            text="Who writes product copy?", field="content_ownership", shared=True)
        db.add(question)
        prior_task = task("manual-catalogue", first.id, done=True, manual=True)
        existing = proposed(prior_task).model_dump()
        source = {"field": first.field, "title": first.title, "value": first.value, "quote": first.quote}
        project.plan_json = json.dumps({**existing, "version": 1, "sources": {first.id: compute_input_hash(source)}})
        db.commit()
        jobs.refresh_existing_plan(db, project)
        state = read(db, project)
        assert state["generation_mode"] == "evidence_only"
        assert next(row for row in state["tasks"] if row["id"] == "manual-catalogue")["done"] is True
        added = next(row for row in state["tasks"] if next_requirement.id in row["source_ids"])
        assert added["state"] == "blocked"
        assert added["blocking_ids"] == [question.id]
        assert state["pending_decisions"][0]["id"] == question.id or any(
            item["id"] == question.id for item in state["pending_decisions"])


def test_planner_lists_only_unanswered_shared_questions_as_scope_decisions(client):
    pid = client.post("/api/projects", json={"name": "Planner question decisions"}).json()["id"]
    with SessionLocal() as db:
        project = db.get(Project, pid)
        db.add_all([
            Question(project_id=pid, text="Shared unanswered question", shared=True),
            Question(project_id=pid, text="Private unanswered question"),
            Question(project_id=pid, text="Answered shared question", shared=True, status="answered"),
            Question(project_id=pid, text="Dismissed shared question", shared=True, dismissed=True),
            Requirement(project_id=pid, title="Unclear requirement", field="feature",
                        category="unclear", value="Need to determine this."),
        ])
        db.commit()

        pending = read(db, project)["pending_decisions"]

        assert [row["title"] for row in pending] == ["Shared unanswered question"]


def test_plan_history_includes_revision_one_snapshot_details(client):
    pid = client.post("/api/projects", json={"name": "First plan revision"}).json()["id"]
    snapshot = {
        "phases": [{"id": "discovery", "title": "Discovery"}],
        "deliverables": [],
        "tasks": [{
            "id": "confirm-hosting",
            "title": "Confirm hosting",
            "description": "Agree on the hosting provider and domain.",
            "phase_id": "discovery",
            "deliverable_id": "",
            "priority": "high",
            "source_ids": ["requirement-1"],
            "dependencies": [],
            "steps": [{"id": "confirm-domain", "title": "Confirm domain", "done": False}],
            "done": False,
            "manual": False,
            "archived": False,
            "acceptance_criteria": ["Hosting and domain are confirmed."],
        }],
    }
    with SessionLocal() as db:
        revision = PlanRevision(
            project_id=pid,
            version=1,
            evidence_revision="evidence-1",
            origin="generated",
            summary="Initial plan",
            content=json.dumps(snapshot),
        )
        db.add(revision)
        db.commit()
        revision_id = revision.id

    response = client.get(f"/api/projects/{pid}/plan/history/{revision_id}")

    assert response.status_code == 200
    data = response.json()
    assert data["version"] == 1
    assert data["summary"] == "Initial plan"
    assert data["plan"]["tasks"][0]["description"] == "Agree on the hosting provider and domain."
    assert data["plan"]["tasks"][0]["acceptance_criteria"] == ["Hosting and domain are confirmed."]


def test_plan_history_does_not_store_duplicate_plan_snapshots(client):
    pid = client.post("/api/projects", json={"name": "Deduplicated plan history"}).json()["id"]
    with SessionLocal() as db:
        project = db.get(Project, pid)
        first = {"phases": [], "deliverables": [], "tasks": []}
        planning.write_revision(db, project, {}, first, "generated", "Initial plan")
        db.commit()

        record = planning.current(project)
        repeated = {**record, "generation_at": "2026-12-18T10:00:00+00:00", "evidence_revision": "new-evidence"}
        planning.write_revision(db, project, record, repeated, "generated", "Synchronized plan")
        db.commit()

        rows = db.scalars(select(PlanRevision).where(PlanRevision.project_id == pid)).all()
        stored = planning.current(project)

    assert stored["version"] == 1
    assert stored["evidence_revision"] == "new-evidence"
    assert len(rows) == 1
    assert client.get(f"/api/projects/{pid}/plan/history").json()[0]["version"] == 1


def test_using_plan_revision_creates_a_new_plan_revision(client):
    pid = client.post("/api/projects", json={"name": "Use a saved plan revision"}).json()["id"]
    with SessionLocal() as db:
        project = db.get(Project, pid)
        first = proposed(task("first", "source"))
        planning.write_revision(db, project, {}, first.model_dump(), "manual", "First plan")
        db.commit()

        current = planning.current(project)
        second = proposed(task("second", "source"))
        planning.write_revision(db, project, current, second.model_dump(), "manual", "Second plan")
        db.commit()
        first_revision = db.scalar(select(PlanRevision).where(
            PlanRevision.project_id == pid, PlanRevision.version == 1,
        ))

    current_revision = client.get(f"/api/projects/{pid}").json()["plan"]["revision"]
    response = client.post(
        f"/api/projects/{pid}/plan/history/{first_revision.id}/use",
        params={"revision": current_revision},
    )

    assert response.status_code == 200, response.text
    assert response.json()["plan"]["version"] == 3
    assert response.json()["plan"]["tasks"][0]["id"] == "first"
    restored = client.get(f"/api/projects/{pid}/plan/history").json()
    assert [row["version"] for row in restored] == [3, 2, 1]
    assert restored[0]["origin"] == "restore"

    with SessionLocal() as db:
        project = db.get(Project, pid)
        record = planning.current(project)
        next_plan = proposed(task("third", "source"))
        planning.write_revision(db, project, record, next_plan.model_dump(), "manual", "Third plan")
        db.commit()
        assert planning.current(project)["version"] == 4


def test_evidence_fallback_preserves_distinct_task_titles_for_shared_requirement(client, monkeypatch):
    monkeypatch.setattr("app.services.jobs.ai.is_configured", lambda: False)
    pid = client.post("/api/projects", json={"name": "Planner title fallback"}).json()["id"]
    with SessionLocal() as db:
        project = db.get(Project, pid)
        requirement = Requirement(project_id=pid, title="Order enquiry", field="feature",
                                  category="confirmed", value="Clients can enquire by email.",
                                  quote="Enquire by email.")
        db.add(requirement)
        db.flush()
        source = {"field": requirement.field, "title": requirement.title,
                  "value": requirement.value, "quote": requirement.quote}
        first = task("confirm-enquiry", requirement.id, title="Confirm the enquiry email address",
                     deliverable_id="enquiry")
        second = task("build-enquiry", requirement.id, title="Build the email enquiry form",
                      deliverable_id="enquiry")
        existing = Plan.model_validate({
            "phases": [{"id": "site", "title": "Website"}],
            "deliverables": [{"id": "enquiry", "title": "Email enquiry",
                              "source_ids": [requirement.id]}],
            "tasks": [first, second],
        })
        project.plan_json = json.dumps({
            **existing.model_dump(),
            "version": 1,
            "sources": {requirement.id: compute_input_hash(source)},
        })
        db.commit()
        job = AnalysisJob(project_id=pid, kind="generate_plan", status="failed",
                          stage="failed", error="Previous planner error")
        db.add(job)
        db.commit()

        result = planning.generate_evidence_plan(db, project, job.id)
        state = planning.read(db, db.get(Project, pid))
        db.refresh(job)

        assert result["generation_mode"] == "evidence_only"
        assert job.status == "done" and job.error == "" and job.finished_at is not None
        active = [row for row in state["tasks"] if not row["archived"]]
        assert {row["id"]: row["title"] for row in active} == {
            "confirm-enquiry": "Confirm the enquiry email address",
            "build-enquiry": "Build the email enquiry form",
        }


@pytest.mark.parametrize("dependencies, reason", [
    (["missing"], "unavailable dependency"), (["catalogue"], "Circular"),
])
def test_plan_rejects_invalid_dependency(dependencies, reason):
    with pytest.raises(ValueError, match=reason):
        proposed(task("catalogue", "accepted", dependencies=dependencies)).validate_links({"accepted"}, {"accepted"})


@pytest.mark.parametrize("code, client_request, amount", [
    ("JPY", "Build a Japanese bakery website. My budget is JPY 250,000.", 250000),
    ("KWD", "Build a gym website. My budget is KWD 650.125.", 650125),
    ("USD", "Build a school website. My budget is 1,250.50 USD.", 125050),
    ("EUR", "Build a bakery site. My budget is USD 950.", None),
])
def test_client_budget_currency_comes_from_exact_evidence(client, code, client_request, amount):
    response = client.post("/api/projects", json={"name": "Currency project", "currency": code, "request_text": client_request})
    assert response.status_code == 201
    data = response.json()
    assert data["currency"] == code
    assert data["budget_paise"] == amount
    if amount is not None:
        assert data["brief"]["sections"]["budget"] == currency.format_amount(amount, code)


def test_currency_conversion_requires_rate_and_uses_target_precision(client):
    created = client.post("/api/projects", json={"name": "Conversion"}).json()
    url = f"/api/projects/{created['id']}"
    client.put(f"{url}/budget", json={"budget_inr": "2500.50"})
    assert client.patch(url, json={"currency": "JPY"}).status_code == 409
    assert client.get(url).json()["budget_paise"] == 250050
    converted = client.patch(url, json={"currency": "JPY", "conversion_rate": "1.5"})
    assert converted.status_code == 200
    assert converted.json()["budget_paise"] == 3751
    assert converted.json()["currency_digits"] == 0


def test_accepting_scope_marks_only_new_work_stale_and_keeps_prices_and_plan(client, project):
    pid = project["id"]
    with SessionLocal() as db:
        stored = db.get(Project, pid)
        req = Requirement(project_id=pid, title="Bakery site", field="feature", category="confirmed", quote="Bakery site")
        change = ScopeChange(project_id=pid, feature_name="Downloadable brochure", change_type="add", quote="Add a downloadable brochure.")
        db.add_all([req, change])
        db.flush()
        task_row = task("bakery", req.id, done=True)
        plan = proposed(task_row).model_dump()
        source = {"field": req.field, "title": req.title, "value": req.value, "quote": req.quote}
        stored.plan_json = json.dumps({**plan, "version": 1, "sources": {req.id: compute_input_hash(source)}})
        db.commit()
        change_id = change.id
        assert read(db, stored)["affected_ids"] == []
    response = client.post(f"/api/scope-changes/{change_id}/decision", json={"decision": "yes"})
    assert response.status_code == 200
    workspace = response.json()["project"]
    assert workspace["plan"]["affected_ids"] == []
    assert workspace["plan"]["stale"] is False
    assert workspace["plan"]["generation_mode"] == "evidence_only"
    assert any(task["done"] for task in workspace["plan"]["tasks"])
    assert any("Downloadable brochure" in task["title"] for task in workspace["plan"]["tasks"])
    assert workspace["totals"]["total_paise"] > 0
    assert any(row["title"] == "Downloadable brochure" for row in workspace["brief"]["sections"]["features"])
    assert workspace["operation"] is None
    with SessionLocal() as db:
        assert db.scalar(select(ScopeChange).where(ScopeChange.id == change_id)).applied


def test_removed_paid_scope_stays_archived_when_optimizer_is_applied(client):
    workspace = client.post("/api/projects", json={
        "name": "Archive cost",
        "request_text": "Build a bakery website with an admin dashboard. My maximum budget is INR 90,000.",
    }).json()
    pid = workspace["id"]
    with SessionLocal() as db:
        removal = ScopeChange(project_id=pid, feature_name="Admin dashboard", change_type="remove",
                              quote="Remove the admin dashboard from agreed scope.")
        db.add(removal)
        db.commit()
        removal_id = removal.id
    decision = client.post(f"/api/scope-changes/{removal_id}/decision", json={"decision": "yes"})
    assert decision.status_code == 200
    estimate = next(row for row in decision.json()["project"]["pricing"] if row["name"] == "Admin dashboard")
    assert estimate["archived"] and not estimate["included"] and estimate["price_paise"] > 0
    result = client.post(f"/api/projects/{pid}/optimize")
    assert result.status_code == 200
    optimization = result.json()
    assert "Admin dashboard" not in optimization["selected"] + optimization["deferred"]
    applied = client.post(f"/api/projects/{pid}/optimize/apply", json={"revision": optimization["revision"]})
    assert applied.status_code == 200
    assert all(not row["included"] for row in applied.json()["pricing"] if row["archived"])


def test_planner_ignores_a_repeated_completed_task_in_model_delta(monkeypatch):
    from app.agents.base import AgentContext, AgentIntent, AgentStatus
    from app.agents.project_planner import ProjectPlannerAgent
    from app.services import ai

    completed = task("catalogue", "original", done=True)
    new = task("brochure", "approved", dependencies=["catalogue"])
    output = proposed(completed, new).model_dump()
    output["tasks"][1] = new
    attempted = []

    def generate(_prompt, _data, _name, schema, **_kwargs):
        attempted.append(schema)
        return output

    monkeypatch.setattr(ai, "_call_provider", generate)
    ctx = AgentContext(project_id="project", session_id="owner", intent=AgentIntent.PLAN_PROJECT,
                       metadata={"planner": {
                           "existing": proposed(completed).model_dump(),
                           "sources": {"original": {}, "approved": {}}, "exclusions": [],
                           "target": ["approved"],
                       }})
    result = ProjectPlannerAgent().execute(None, ctx, None)
    assert result.status == AgentStatus.COMPLETED
    assert len(attempted) == 1
    assert "done" not in attempted[0]["$defs"]["ProposedTask"]["properties"]
    assert [(task["id"], task["done"]) for task in result.data["tasks"]] == [("catalogue", True), ("brochure", False)]


def test_currency_marker_keeps_an_explicit_dollar_currency():
    assert currency.quoted_amount("Budget USD $1,200", "CAD") == (None, "USD")
    assert currency.quoted_amount("Budget $1,200 USD", "CAD") == (None, "USD")


def test_background_plan_applies_only_approved_delta_and_preserves_history(client, project, monkeypatch):
    import time

    from app.services import ai, planning

    pid = project["id"]
    base = f"/api/projects/{pid}"
    with SessionLocal() as db:
        stored = db.get(Project, pid)
        original = Requirement(project_id=pid, title="Catalogue", field="feature", category="confirmed",
                               quote="Show a catalogue.")
        change = ScopeChange(project_id=pid, feature_name="Downloadable brochure", change_type="add",
                             quote="Add a downloadable brochure.")
        db.add_all([original, change])
        db.commit()
        original_id, change_id = original.id, change.id
        context = planning.evidence.collect(db, stored)
        seed = proposed(task("catalogue", original_id, done=True))
        record = {
            **seed.model_dump(),
            "sources": {original_id: compute_input_hash(context["sources"][original_id])},
            "evidence_revision": planning.evidence.revision(context),
        }
        planning.write_revision(db, stored, {}, record, "generated", "Initial plan")
        db.commit()

    provider_calls = []

    def provider(_prompt, data, name, _schema, **_kwargs):
        if name == "project_brief_document":
            raise ai.AIUnavailable("Brief synthesis is outside this planner regression")
        if name == "plan_quality_review":
            return {"approved": True, "violations": []}
        assert name == "project_plan"
        inputs = json.loads(data)
        provider_calls.append(inputs["sources"])
        [source] = inputs["target"]
        assert inputs["sources"][source]["title"] == "Downloadable brochure"
        return {
            "phases": [],
            "deliverables": [{"id": "deliver-brochure", "title": "Downloadable brochure", "source_ids": [source]}],
            "tasks": [task("brochure", source, dependencies=["catalogue"],
                           acceptance_criteria=["A client can download the brochure."])],
        }

    monkeypatch.setattr(ai, "is_configured", lambda: True)
    monkeypatch.setattr(ai, "_call_provider", provider)
    accepted = client.post(f"/api/scope-changes/{change_id}/decision", json={"decision": "yes"})
    assert accepted.status_code == 200
    deadline = time.monotonic() + 5
    # Observe persistence directly. Opening the planner cannot be the trigger.
    while time.monotonic() < deadline:
        with SessionLocal() as db:
            plan = planning.current(db.get(Project, pid))
        if plan["version"] == 2:
            break
        time.sleep(.03)
    assert plan["version"] == 2
    assert len(provider_calls) == 1
    workspace = client.get(base).json()
    assert workspace["plan"]["progress"] == {"total": 2, "completed": 1, "percent": 50}
    assert workspace["plan"]["affected_ids"] == []
    brochure = workspace["plan"]["tasks"][1]
    assert brochure["provenance"][0]["quote"] == "Add a downloadable brochure."
    assert brochure["provenance"][0]["scope_ids"] == [change_id]
    history = client.get(f"{base}/plan/history").json()
    assert [row["version"] for row in history] == [2, 1]
    earlier = client.get(f"{base}/plan/history/{history[1]['id']}").json()
    assert [row["id"] for row in earlier["plan"]["tasks"]] == ["catalogue"]


def test_plan_derives_deliverable_evidence_from_its_validated_children():
    previous = proposed(task("catalogue", "site", done=True))
    new = task("brochure", "brochure", deliverable_id="deliver-catalogue")
    candidate = Plan.model_validate({
        "phases": [],
        "deliverables": [],
        "tasks": [new],
    })
    result = merge_plan({
        "existing": previous.model_dump(),
        "sources": {"site": {}, "brochure": {}},
        "target": ["brochure"],
        "evidence_revision": "updated",
    }, candidate)
    assert result.deliverables[0].source_ids == ["site", "brochure"]
    assert result.tasks[0].done


def test_context_only_revision_does_not_add_unrelated_work():
    previous = proposed(task("catalogue", "site"))
    with pytest.raises(ValueError, match="Context-only changes"):
        merge_plan({
            "existing": previous.model_dump(),
            "sources": {"site": {}},
            "target": ["site"],
            "context_only": True,
            "evidence_revision": "new budget context",
        }, proposed(task("unrelated", "site")))
