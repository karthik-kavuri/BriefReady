"""Regressions for automatic planning, client question boundaries, and shared reversal UI data."""
import json

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.collaboration_models import CollaborationReview, ProjectActivity
from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import ClientResponse, Project, Question, Requirement
from app.revision_models import ProjectRevision
from app.services import ai, planning
from conftest import ensure_account


def setup_shared_project(client, monkeypatch, name):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = client.post("/api/projects", json={"name": name}).json()["id"]
    assert client.post(f"/api/collaboration/owner/{pid}/group", json={"name": name}).status_code == 201
    return pid


def add_connection(client, pid, name, permissions):
    member = client.post(f"/api/projects/{pid}/members", json={
        "name": name, "password": "corrections-password", "permissions": permissions})
    assert member.status_code == 201, member.text
    browser = TestClient(app)
    ensure_account(browser, "client")
    connection = browser.post("/api/client/projects", json=member.json()["credentials"])
    assert connection.status_code == 200, connection.text
    return browser, f"/api/collaboration/client/{connection.json()['id']}", member.json()["member"]


def test_creation_and_requirement_edits_auto_sync_plan_and_preserve_manual_completed_work(client, monkeypatch):
    monkeypatch.setattr(ai, "is_configured", lambda: False)
    created = client.post("/api/projects", json={
        "name": "Automatic plan", "request_text": "Build a bakery catalogue website with product pages. No online payments.",
    })
    assert created.status_code == 201, created.text
    pid = created.json()["id"]
    base = f"/api/projects/{pid}"

    initial = client.get(base).json()
    plan = initial["plan"]
    assert plan["generation_mode"] == "evidence_only"
    assert len(plan["tasks"]) >= 2
    assert plan["source_labels"]
    confirmed = [row for row in initial["requirements"]
                 if row["category"] == "confirmed" and row["status"] == "active" and row["field"] == "feature"]
    assert len(confirmed) >= 2

    # Mark one task completed and manually edit another task's protected fields.
    with SessionLocal() as db:
        stored = db.get(Project, pid)
        model = planning.structure(planning.current(stored))
    for row in model.tasks:
        row.steps = [step.model_copy(update={"done": False}) for step in row.steps]
    completed, edited = model.tasks[0], model.tasks[1]
    completed_id, completed_description = completed.id, completed.description
    completed.done = True
    completed.steps = [step.model_copy(update={"done": True}) for step in completed.steps]
    edited.id, edited.title, edited.priority = edited.id, "My protected task title", "high"
    edited_id = edited.id
    saved = client.patch(f"{base}/plan", json={
        "plan": model.model_dump(), "revision": initial["plan"]["revision"]})
    assert saved.status_code == 200, saved.text
    after_manual = client.get(base).json()["plan"]
    assert next(row for row in after_manual["tasks"] if row["id"] == completed_id)["done"] is True
    assert next(row for row in after_manual["tasks"] if row["id"] == edited_id)["title"] == "My protected task title"

    # Finishing analysis/editing a confirmed requirement refreshes the plan in place.
    # It must not erase completed work or protected manual edits.
    first_source = confirmed[0]["id"]
    second_source = confirmed[1]["id"]
    if completed.source_ids and first_source not in completed.source_ids:
        first_source = next((row["id"] for row in confirmed
                             if row["id"] in completed.source_ids), first_source)
    if edited.source_ids and second_source not in edited.source_ids:
        second_source = next((row["id"] for row in confirmed
                              if row["id"] in edited.source_ids), second_source)
    updated_completed = client.patch(f"/api/requirements/{first_source}", json={
        "value": "Updated completed scope value."})
    assert updated_completed.status_code == 200, updated_completed.text
    after_completed_edit = client.get(base).json()["plan"]
    kept_completed = next(row for row in after_completed_edit["tasks"] if row["id"] == completed_id)
    assert kept_completed["done"] is True
    assert kept_completed["description"] == completed_description
    assert kept_completed["steps"] == next(row for row in after_manual["tasks"] if row["id"] == completed_id)["steps"]

    updated_edited = client.patch(f"/api/requirements/{second_source}", json={
        "value": "Updated manual task scope value."})
    assert updated_edited.status_code == 200, updated_edited.text
    refreshed = client.get(base).json()
    kept_edited = next(row for row in refreshed["plan"]["tasks"] if row["id"] == edited_id)
    assert kept_edited["title"] == "My protected task title"
    assert kept_edited["priority"] == "high"
    assert "Updated manual task scope value." in kept_edited["description"]
    assert refreshed["plan"]["version"] > after_manual["version"]
    # Automatic updates are reflected in authorized client progress without leaking tasks.
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    assert client.post(f"/api/collaboration/owner/{pid}/group", json={"name": "Automatic plan"}).status_code == 201
    member = client.post(f"{base}/members", json={
        "name": "Progress viewer", "password": "corrections-password", "permissions": ["progress"]})
    assert member.status_code == 201, member.text
    browser = TestClient(app)
    ensure_account(browser, "client")
    connection = browser.post("/api/client/projects", json=member.json()["credentials"]).json()["id"]
    projection = browser.get(f"/api/collaboration/client/{connection}/project").json()
    assert projection["progress"] == refreshed["plan"]["progress"]["percent"]
    assert "tasks" not in projection["plan"] and "tasks" not in projection


def test_client_question_suggestions_are_read_only_and_submission_records_one_answer(client, monkeypatch):
    pid = setup_shared_project(client, monkeypatch, "Question boundaries")
    base = f"/api/projects/{pid}"
    shared = client.post(f"{base}/questions", json={"text": "Who supplies product descriptions?"}).json()
    private = client.post(f"{base}/questions", json={"text": "Internal launch risk?"}).json()
    client.post(f"{base}/questions/share", json={"question_ids": [shared["id"]]})
    browser, shared_api, _ = add_connection(client, pid, "Client reviewer", ["answer", "reversal"])

    # Suggestions are read-only: viewing them never creates a response, review or activity.
    with SessionLocal() as db:
        revisions_before = len(db.scalars(select(ProjectRevision).where(ProjectRevision.project_id == pid)).all())
        reviews_before = len(db.scalars(select(CollaborationReview).where(CollaborationReview.project_id == pid)).all())
        activity_before = len(db.scalars(select(ProjectActivity).where(ProjectActivity.project_id == pid)).all())
    monkeypatch.setattr(settings, "ai_enabled", False)
    for _ in range(2):
        suggestions = browser.get(f"{shared_api}/suggestions")
        assert suggestions.status_code == 200, suggestions.text
        assert [row["question_id"] for row in suggestions.json()["items"]] == [shared["id"]]
        assert suggestions.json()["items"][0]["alternatives"]
    with SessionLocal() as db:
        assert db.scalars(select(ClientResponse).where(ClientResponse.project_id == pid)).all() == []
        assert len(db.scalars(select(CollaborationReview).where(CollaborationReview.project_id == pid)).all()) == reviews_before
        assert len(db.scalars(select(ProjectRevision).where(ProjectRevision.project_id == pid)).all()) == revisions_before
        assert len(db.scalars(select(ProjectActivity).where(ProjectActivity.project_id == pid)).all()) == activity_before
        assert not db.scalars(select(ProjectActivity).where(
            ProjectActivity.project_id == pid, ProjectActivity.kind == "answer_applied")).all()
        assert db.get(Question, shared["id"]).status == "open"
        assert not db.scalars(select(Question).where(
            Question.project_id == pid, Question.id == private["id"], Question.shared.is_(True))).all()

    # Only explicit submission creates the answer, activity and attributed revision.
    submitted = browser.post(f"{shared_api}/reviews", json={
        "kind": "answer", "entity_id": shared["id"], "body": "Our team supplies product descriptions."})
    assert submitted.status_code == 201, submitted.text
    assert submitted.json()["status"] == "accepted"
    with SessionLocal() as db:
        assert len(db.scalars(select(ClientResponse).where(ClientResponse.project_id == pid)).all()) == 1
        answer_activity = db.scalars(select(ProjectActivity).where(
            ProjectActivity.project_id == pid, ProjectActivity.kind == "answer_applied")).all()
        assert len(answer_activity) == 1
        answer_revisions = db.scalars(select(ProjectRevision).where(
            ProjectRevision.project_id == pid, ProjectRevision.operation == "client_answer")).all()
        assert len(answer_revisions) == 1
        assert db.get(Question, shared["id"]).status == "answered"
    history = browser.get(f"{shared_api}/questions/{shared['id']}/answer-history").json()
    assert history["items"][0]["body"] == "Our team supplies product descriptions."
    assert history["items"][0]["current"] is True

    # Re-opening the question and closing the editor makes no API change; editing is explicit.
    before_edit = browser.get(f"{shared_api}/project").json()["questions"][0]
    assert before_edit["answer"] == "Our team supplies product descriptions."
    edited = browser.post(f"{shared_api}/reviews", json={
        "kind": "answer", "entity_id": shared["id"], "body": "Our support team supplies descriptions."})
    assert edited.status_code == 201, edited.text
    history = browser.get(f"{shared_api}/questions/{shared['id']}/answer-history").json()
    assert len(history["items"]) == 2 and sum(row["current"] for row in history["items"]) == 1
    assert {row["body"] for row in history["items"]} == {
        "Our team supplies product descriptions.", "Our support team supplies descriptions."}


def test_group_activity_only_marks_personal_changes_reversible_for_their_owner(client, monkeypatch):
    pid = setup_shared_project(client, monkeypatch, "Owned reversals")
    base = f"/api/projects/{pid}"
    owner_api = f"/api/collaboration/owner/{pid}"
    browser, client_api, member = add_connection(client, pid, "Client owner", ["answer", "activity", "reversal"])
    question = client.post(f"{base}/questions", json={"text": "Who writes descriptions?"}).json()
    client.post(f"{base}/questions/share", json={"question_ids": [question["id"]]})

    # Owner change: only the owner sees it as reversible.
    owner_change = client.put(f"{base}/budget", json={"budget_inr": "42000"})
    assert owner_change.status_code == 200, owner_change.text
    owner_events = client.get(f"{owner_api}/activity", params={"mine": "true"}).json()["items"]
    owner_budget = next(row for row in owner_events if row["kind"] == "budget_updated")
    assert owner_budget["revision_reversible"] is True
    client_events = browser.get(f"{client_api}/activity", params={"mine": "true", "q": "budget"}).json()["items"]
    assert client_events == []
    client_changes = browser.get(f"{client_api}/changes").json()["items"]
    assert all(row["id"] != owner_budget["revision_id"] for row in client_changes)
    assert browser.get(f"{client_api}/changes/{owner_budget['revision_id']}").status_code == 404

    # Client answer change: only that client may revert it and the owner's group feed marks it read-only.
    answer = browser.post(f"{client_api}/reviews", json={
        "kind": "answer", "entity_id": question["id"], "body": "I will write the descriptions."})
    assert answer.status_code == 201, answer.text
    client_events = browser.get(f"{client_api}/activity", params={"mine": "true"}).json()["items"]
    answer_event = next(row for row in client_events if row["kind"] == "answer_applied")
    assert answer_event["revision_reversible"] is True
    assert answer_event["revision_reverted"] is False
    client_changes = browser.get(f"{client_api}/changes", params={"q": "descriptions"}).json()["items"]
    assert len(client_changes) == 1 and client_changes[0]["reversible"] is True
    assert client_changes[0]["question_id"] == question["id"]
    assert browser.get(f"{client_api}/changes", params={"q": "nothing-matches"}).json()["items"] == []
    owner_group = client.get(f"{owner_api}/activity", params={"q": "answered"}).json()["items"]
    owner_answer = next(row for row in owner_group if row["kind"] == "answer_applied")
    assert owner_answer["revision_reversible"] is False
    assert owner_answer["revision_reverted"] is False
    owner_changes = client.get(f"{owner_api}/changes", params={"q": "answered"}).json()["items"]
    assert all(row["id"] != answer_event["revision_id"] for row in owner_changes)
    assert client.get(f"{owner_api}/changes", params={"q": "nothing-matches-projects"}).json()["items"] == []
    assert client.get(f"{owner_api}/changes", params={"q": "budget"}).json()["items"]
    owner_history = client.get(f"{base}/history").json()
    client_revision = next(row for row in owner_history if row["id"] == answer_event["revision_id"])
    assert client_revision["reversible"] is False
    assert client.post(f"{base}/history/{client_revision['id']}", json={
        "operation": "revert", "current_revision": client_revision["id"], "reason": "Not mine",
        "confirmed": True}).status_code == 403


def test_owner_answer_history_restores_a_selected_personal_version(client, monkeypatch):
    pid = setup_shared_project(client, monkeypatch, "Freelancer answer history")
    base = f"/api/projects/{pid}"
    owner_api = f"/api/collaboration/owner/{pid}"
    question = client.post(f"{base}/questions", json={"text": "Who writes descriptions?"}).json()
    assert client.patch(f"/api/questions/{question['id']}", json={"answer": "The client writes descriptions."}).status_code == 200
    assert client.patch(f"/api/questions/{question['id']}", json={"answer": "Our team writes descriptions."}).status_code == 200
    unrelated = client.post(f"{base}/questions", json={"text": "Who checks the work?"}).json()
    client.patch(f"/api/questions/{unrelated['id']}", json={"answer": "Our team checks the work."})

    history = client.get(f"{owner_api}/questions/{question['id']}/answer-history/owner")
    assert history.status_code == 200, history.text
    data = history.json()
    assert data["can_set"] is True
    assert [item["number"] for item in data["items"]] == [2, 1]
    previous = next(item for item in data["items"] if item["body"] == "The client writes descriptions.")
    assert not previous["current"]

    client.patch(f"/api/questions/{unrelated['id']}", json={"answer": "A second team checks the work."})
    restored = client.post(
        f"{owner_api}/questions/{question['id']}/answer-history/{previous['id']}/restore",
        json={"current_revision": data["current_revision"]},
    )
    assert restored.status_code == 200, restored.text
    current = client.get(base).json()["questions"]
    assert next(item for item in current if item["id"] == question["id"])["answer"] == previous["body"]
    assert next(item for item in current if item["id"] == unrelated["id"])["answer"] == "A second team checks the work."


def test_owner_answer_history_rejects_stale_or_client_owned_answers(client, monkeypatch):
    pid = setup_shared_project(client, monkeypatch, "Protected answer history")
    base = f"/api/projects/{pid}"
    owner_api = f"/api/collaboration/owner/{pid}"
    question = client.post(f"{base}/questions", json={"text": "Who writes descriptions?"}).json()
    client.patch(f"/api/questions/{question['id']}", json={"answer": "Our team writes descriptions."})
    history = client.get(f"{owner_api}/questions/{question['id']}/answer-history/owner").json()
    earlier = history["items"][0]

    client.patch(f"/api/questions/{question['id']}", json={"answer": "The product team writes descriptions."})
    stale = client.post(
        f"{owner_api}/questions/{question['id']}/answer-history/{earlier['id']}/restore",
        json={"current_revision": history["current_revision"]},
    )
    assert stale.status_code == 409

    client.patch(f"/api/questions/{question['id']}", json={"answer": ""})
    browser, client_api, _ = add_connection(client, pid, "Client author", ["answer"])
    client.post(f"{base}/questions/share", json={"question_ids": [question["id"]]})
    submitted = browser.post(f"{client_api}/reviews", json={
        "kind": "answer", "entity_id": question["id"], "body": "The client owns this answer."})
    assert submitted.status_code == 201, submitted.text
    current_history = client.get(f"{owner_api}/questions/{question['id']}/answer-history/owner").json()
    assert current_history["can_set"] is False
    blocked = client.post(
        f"{owner_api}/questions/{question['id']}/answer-history/{earlier['id']}/restore",
        json={"current_revision": current_history["current_revision"]},
    )
    assert blocked.status_code == 409


def test_client_budget_answer_updates_the_project_budget_and_requirements(client, monkeypatch):
    monkeypatch.setattr(ai, "is_configured", lambda: False)
    pid = setup_shared_project(client, monkeypatch, "Budget answer propagation")
    question = client.post(f"/api/projects/{pid}/questions", json={
        "text": "What is the approved project budget?", "field": "budget",
    }).json()
    client.post(f"/api/projects/{pid}/questions/share", json={"question_ids": [question["id"]]})
    browser, client_api, _ = add_connection(client, pid, "Budget client", ["answer"])

    answer = browser.post(f"{client_api}/reviews", json={
        "kind": "answer", "entity_id": question["id"], "body": "INR 75,000",
    })
    assert answer.status_code == 201, answer.text
    assert answer.json()["status"] == "accepted"
    with SessionLocal() as db:
        project = db.get(Project, pid)
        assert project.client_budget_paise == 7_500_000
        assert project.budget_source == "client"
        budget = db.scalars(select(Requirement).where(
            Requirement.project_id == pid, Requirement.field == "budget",
            Requirement.status == "active",
        )).first()
        assert budget.value == "INR 75,000"


def test_client_budget_answer_does_not_replace_manual_budget(client, monkeypatch):
    monkeypatch.setattr(ai, "is_configured", lambda: False)
    pid = setup_shared_project(client, monkeypatch, "Manual budget protection")
    saved = client.put(f"/api/projects/{pid}/budget", json={"budget_inr": "42000"})
    assert saved.status_code == 200, saved.text
    question = client.post(f"/api/projects/{pid}/questions", json={
        "text": "What is the approved project budget?", "field": "budget",
    }).json()
    client.post(f"/api/projects/{pid}/questions/share", json={"question_ids": [question["id"]]})
    browser, client_api, _ = add_connection(client, pid, "Budget client", ["answer"])

    answer = browser.post(f"{client_api}/reviews", json={
        "kind": "answer", "entity_id": question["id"], "body": "INR 75,000",
    })
    assert answer.status_code == 201, answer.text
    with SessionLocal() as db:
        project = db.get(Project, pid)
        assert project.client_budget_paise == 4_200_000
        assert project.budget_source == "manual"


def test_client_budget_answer_with_other_currency_does_not_set_project_budget(client, monkeypatch):
    monkeypatch.setattr(ai, "is_configured", lambda: False)
    pid = setup_shared_project(client, monkeypatch, "Currency mismatch budget")
    question = client.post(f"/api/projects/{pid}/questions", json={
        "text": "What is the approved project budget?", "field": "budget",
    }).json()
    client.post(f"/api/projects/{pid}/questions/share", json={"question_ids": [question["id"]]})
    browser, client_api, _ = add_connection(client, pid, "Budget client", ["answer"])

    answer = browser.post(f"{client_api}/reviews", json={
        "kind": "answer", "entity_id": question["id"], "body": "USD 75,000",
    })
    assert answer.status_code == 201, answer.text
    with SessionLocal() as db:
        project = db.get(Project, pid)
        assert project.client_budget_paise is None
        assert project.budget_source == "unknown"


def test_question_sharing_is_limited_to_selected_client_members(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_enabled", False)
    pid = setup_shared_project(client, monkeypatch, "Targeted question sharing")
    question = client.post(f"/api/projects/{pid}/questions", json={
        "text": "Which team owns the catalogue?", "field": "general",
    }).json()
    first, first_api, first_member = add_connection(client, pid, "First client", ["answer"])
    second, second_api, _ = add_connection(client, pid, "Second client", ["answer"])

    shared = client.post(f"/api/projects/{pid}/questions/share", json={
        "question_ids": [question["id"]], "member_ids": [first_member["id"]],
    })
    assert shared.status_code == 200, shared.text
    assert shared.json()["questions"][0]["shared_with"] == [first_member["id"]]
    assert question["id"] in {row["id"] for row in first.get(f"{first_api}/project").json()["questions"]}
    assert question["id"] not in {row["id"] for row in second.get(f"{second_api}/project").json()["questions"]}
    first_connection = first_api.rsplit("/", 1)[-1]
    second_connection = second_api.rsplit("/", 1)[-1]
    first_summary = next(row for row in first.get("/api/client/projects").json()["projects"]
                         if row["id"] == first_connection)
    second_summary = next(row for row in second.get("/api/client/projects").json()["projects"]
                          if row["id"] == second_connection)
    assert first_summary["open_questions"] == 1
    assert second_summary["open_questions"] == 0
    second_suggestions = second.get(f"{second_api}/suggestions")
    assert second_suggestions.status_code == 200, second_suggestions.text
    assert question["id"] not in {row["question_id"] for row in second_suggestions.json()["items"]}
    denied = second.post(f"{second_api}/reviews", json={
        "kind": "answer", "entity_id": question["id"], "body": "The client team.",
    })
    assert denied.status_code == 404


def test_group_creation_does_not_create_initial_activity(client, monkeypatch):
    pid = setup_shared_project(client, monkeypatch, "Quiet group start")
    with SessionLocal() as db:
        initial = db.scalars(select(ProjectActivity).where(
            ProjectActivity.project_id == pid, ProjectActivity.kind == "group_created",
        )).all()
    assert initial == []


def test_failed_brief_refresh_still_syncs_plan_from_committed_evidence(client, monkeypatch):
    from app.models import AnalysisJob, RequestSnapshot
    from app.services import jobs, workspace

    monkeypatch.setattr(ai, "is_configured", lambda: False)
    created = client.post("/api/projects", json={
        "name": "Failed refresh sync",
        "request_text": "Build a bakery catalogue website with product pages.",
    })
    assert created.status_code == 201, created.text
    pid = created.json()["id"]
    with SessionLocal() as db:
        db.add(RequestSnapshot(project_id=pid, seq=99,
                               text="Build a bakery catalogue website with product pages and contact form."))
        db.add(Requirement(project_id=pid, field="feature", title="Contact form",
                           value="Contact form", category="confirmed", quote="contact form"))
        job = AnalysisJob(project_id=pid, kind="refresh_brief", status="queued",
                          stage="queued", payload_json="{}")
        db.add(job)
        db.commit()
        project = db.get(Project, pid)
        revision = planning.read(db, project)["source_revision"]
        job_id = job.id

    monkeypatch.setattr(ai, "is_configured", lambda: True)
    monkeypatch.setattr(workspace, "refresh_brief",
                        lambda *args, **kwargs: (_ for _ in ()).throw(ai.AIUnavailable("provider unavailable")))
    started = []
    monkeypatch.setattr(jobs, "_start_worker", started.append)
    jobs._run_job(job_id)

    with SessionLocal() as db:
        failed = db.get(AnalysisJob, job_id)
        assert failed.status == "failed"
        queued = db.scalars(select(AnalysisJob).where(
            AnalysisJob.project_id == pid, AnalysisJob.kind == "generate_plan",
            AnalysisJob.status == "queued")).all()
        assert len(queued) == 1
        assert json.loads(queued[0].payload_json)["evidence_revision"] == revision
        # Do not leave a queued job behind for later tests that start the app.
        queued[0].status, queued[0].stage = "failed", "test-cleanup"
        db.commit()


def test_freelancer_answer_updates_brief_and_plan_and_keeps_client_budget_conflict(client, monkeypatch):
    monkeypatch.setattr(ai, "is_configured", lambda: False)
    pid = client.post("/api/projects", json={
        "name": "Synchronized catalogue", "request_text": "Build a catalogue website. Budget is INR 40,000.",
    }).json()["id"]
    base = f"/api/projects/{pid}"
    initial = client.get(base).json()
    hosting = client.post(f"{base}/questions", json={
        "field": "hosting", "text": "Where should the website be hosted?",
    }).json()
    answer = client.patch(f"/api/questions/{hosting['id']}", json={"answer": "Host the website on Vercel."})
    assert answer.status_code == 200, answer.text
    updated = client.get(base).json()
    assert updated["brief"]["sections"]["hosting"] == "Host the website on Vercel."
    assert updated["plan"]["version"] > initial["plan"]["version"]
    hosting_ids = {key for key, name in updated["plan"]["source_labels"].items() if "Hosting" in name}
    assert hosting_ids
    assert any(hosting_ids.intersection(task["source_ids"]) for task in updated["plan"]["tasks"] if not task["archived"])
    assert updated["pricing"] == initial["pricing"]
    budget = client.post(f"{base}/questions", json={"field": "budget", "text": "What is the confirmed budget?"}).json()
    answer = client.patch(f"/api/questions/{budget['id']}", json={"answer": "INR 35,000"})
    assert answer.status_code == 200, answer.text
    reviewed = client.get(base).json()
    assert reviewed["totals"]["budget_paise"] == 4_000_000
    [conflict] = [row for row in reviewed["conflicts"] if row["field"] == "budget" and row["status"] == "open"]
    resolved = client.post(f"/api/conflicts/{conflict['id']}/resolve", json={"choice": "accept_new"})
    assert resolved.status_code == 200, resolved.text
    final = client.get(base).json()
    assert final["totals"]["budget_paise"] == 3_500_000
    assert final["brief"]["sections"]["budget"] == "INR 35,000"
    assert final["plan"]["applied_source_revision"] == final["plan"]["source_revision"]


def test_budget_approval_cap_is_distinct_from_quoted_estimate(client, monkeypatch):
    monkeypatch.setattr(ai, "is_configured", lambda: False)
    pid = setup_shared_project(client, monkeypatch, "Approval ceiling")
    base = f"/api/projects/{pid}"
    assert client.post(f"{base}/pricing", json={"name": "Catalogue website", "price_inr": 22000}).status_code == 201
    browser, client_api, _ = add_connection(client, pid, "Budget reviewer", ["answer", "brief", "progress"])
    question = client.post(f"{base}/questions", json={"text": "What budget can you approve?", "field": "budget"}).json()
    assert client.post(f"{base}/questions/share", json={"question_ids": [question["id"]]}).status_code == 200

    text = ("I can approve up to 10000 INR for this project, covering the estimated total of INR 22,000 "
            "shown in the brief. If any work would exceed that, please come back to me before proceeding.")
    data = {"kind": "answer", "entity_id": question["id"], "body": text}
    first = browser.post(f"{client_api}/reviews", json=data)
    assert first.status_code == 201, first.text
    project = client.get(base).json()
    assert project["budget_paise"] == 1_000_000
    assert project["totals"]["total_paise"] == 2_200_000
    assert project["totals"]["over_budget_paise"] == 1_200_000
    assert project["brief"]["sections"]["budget"] == "INR 10,000"
    q = browser.get(f"{client_api}/project").json()["questions"][0]
    assert q["answer"] == text
    assert q["budget_answer"]["status"] == "applied"
    assert q["budget_answer"]["quote"] == "I can approve up to 10000 INR"

    # A previously saved answer without a committed budget can be resent verbatim.
    with SessionLocal() as db:
        stored = db.get(Project, pid)
        stored.client_budget_paise = None
        stored.budget_source = "unknown"
        response = db.get(ClientResponse, q["answer_response_id"])
        metadata = json.loads(response.analysis_json)
        metadata.pop("budget_answer")
        response.analysis_json = json.dumps(metadata)
        db.commit()
    repaired = browser.post(f"{client_api}/reviews", json=data)
    assert repaired.status_code == 201, repaired.text
    assert repaired.json()["id"] != first.json()["id"]
    assert client.get(base).json()["budget_paise"] == 1_000_000
    assert browser.post(f"{client_api}/reviews", json=data).json()["id"] == repaired.json()["id"]

    # A later ceiling cannot silently replace a budget that was already agreed.
    edited = browser.post(f"{client_api}/reviews", json={**data, "body": "We can approve up to INR 12,000. The estimate is INR 22,000."})
    assert edited.status_code == 201, edited.text
    project = client.get(base).json()
    assert project["budget_paise"] == 1_000_000
    [conflict] = [row for row in project["conflicts"] if row["field"] == "budget" and row["status"] == "open"]
    assert conflict["new_value"] == "INR 12,000"
    assert browser.get(f"{client_api}/project").json()["questions"][0]["budget_answer"]["status"] == "review"
    approved = client.post(f"/api/conflicts/{conflict['id']}/resolve", json={"choice": "accept_new"})
    assert approved.status_code == 200, approved.text
    assert browser.get(f"{client_api}/project").json()["questions"][0]["budget_answer"]["status"] == "applied"


def test_conditional_or_alternative_caps_do_not_validate_as_agreed_budgets():
    from app.services.currency import explicit_budget_caps

    for text in (
        "I can approve up to 10,000 INR if the board agrees.",
        "If the board agrees, I can approve up to INR 10,000.",
        "I can approve up to INR 10,000 or INR 12,000.",
        "I can approve up to USD 10,000.",
    ):
        matches = explicit_budget_caps(text, "INR")
        assert matches and all(amount is None for amount, _ in matches), text


def test_auto_shared_unapproved_brief_does_not_lock_client_answer_reversal(client, monkeypatch):
    monkeypatch.setattr(ai, "is_configured", lambda: False)
    pid = setup_shared_project(client, monkeypatch, "Shared draft undo")
    base = f"/api/projects/{pid}"
    browser, client_api, _ = add_connection(client, pid, "Answer author", ["answer", "brief", "approve", "reversal"])
    question = client.post(f"{base}/questions", json={"text": "What budget can you approve?", "field": "budget"}).json()
    assert client.post(f"{base}/questions/share", json={"question_ids": [question["id"]]}).status_code == 200
    assert client.patch(f"{base}/brief/sharing", json={"shared": True}).status_code == 200
    assert browser.post(f"{client_api}/reviews", json={
        "kind": "answer", "entity_id": question["id"], "body": "Our maximum budget is INR 10,000.",
    }).status_code == 201
    [change] = browser.get(f"{client_api}/changes").json()["items"]
    preview = browser.get(f"{client_api}/changes/{change['id']}/preview").json()
    assert not preview["blockers"]
    brief = browser.get(f"{client_api}/project").json()["shared_brief"]
    assert "10,000" in brief["body"]
    undo = browser.post(f"{client_api}/changes/{change['id']}/revert", json={
        "current_revision": preview["current_revision"], "confirmed": True,
    })
    assert undo.status_code == 200, undo.text
    assert client.get(base).json()["budget_paise"] is None
    assert browser.get(f"{client_api}/project").json()["questions"][0]["status"] == "open"
    assert brief["revision"] in {row["revision"] for row in browser.get(f"{client_api}/brief/history").json()["items"]}


def test_pending_budget_only_keeps_the_shared_document_current(client, monkeypatch, project):
    from app.models import Conflict
    from app.services import brief_document, workspace

    with SessionLocal() as db:
        stored = db.get(Project, project["id"])
        stored.client_budget_paise = 1_000_000
        stored.budget_source = "client"
        draft = workspace.working_brief(db, stored)
        db.add(Requirement(project_id=stored.id, field="feature", category="confirmed", title="Catalogue"))
        db.flush()
        db.refresh(stored)
        facts = workspace.compose_brief(db, stored)
        generated = {"title": stored.name, "sections": []}
        rich, text = brief_document.render(generated)
        draft.content = json.dumps({**facts, "generated_document": generated, "rich_document": rich,
                                    "rich_document_text": text, "document_fact_hashes": workspace.brief_fingerprints(stored, facts)})
        db.commit()
        db.add(Conflict(project_id=stored.id, field="budget", previous_value="INR 10,000", new_value="INR 9,000"))
        db.commit()
        monkeypatch.setattr(ai, "is_configured", lambda: True)
        def unexpected_generation(*args):
            raise AssertionError("Pending budget proposal should not regenerate a shared document")

        monkeypatch.setattr(brief_document, "generate", unexpected_generation)
        refreshed = workspace.refresh_brief(db, stored)
        assert refreshed.sections["rich_document"] == rich
        assert refreshed.sections["budget_conflict"]["proposed"] == "INR 9,000"
        assert not refreshed.stale
