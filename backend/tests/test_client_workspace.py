"""Client workspace parity: sharing, privacy, read-only progress and My Activity."""
import json
from datetime import datetime, timezone

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import Project, Requirement
from app.services import ai, jobs, workspace
from conftest import ensure_account


def setup_project(client, name="Client workspace"):
    pid = client.post("/api/projects", json={"name": name}).json()["id"]
    assert client.post(f"/api/collaboration/owner/{pid}/group", json={"name": name}).status_code == 201
    return pid


def add_member(client, pid, name, permissions):
    response = client.post(f"/api/projects/{pid}/members", json={
        "name": name, "password": "client-workspace-password", "permissions": permissions})
    assert response.status_code == 201, response.text
    return response.json()


def connect(browser, member):
    ensure_account(browser, "client")
    response = browser.post("/api/client/projects", json=member["credentials"])
    assert response.status_code == 200, response.text
    return response.json()["id"]


def test_answer_permission_exposes_all_project_questions_and_client_suggestions(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = setup_project(client, "Sharing")
    owner = f"/api/collaboration/owner/{pid}"
    member = add_member(client, pid, "Client", ["requirements", "scope", "budget", "estimates", "answer"])
    assert member["member"]["permissions"] == ["answer", "chat"]
    assert client.post(f"/api/projects/{pid}/members", json={
        "name": "Bad", "password": "client-workspace-password", "permissions": ["unknown"]}).status_code == 422
    config = client.get(f"/api/projects/{pid}/members").json()
    assert set(config["permissions"]) == {
        "answer", "brief", "approve", "request_revision", "progress", "tasks",
        "chat", "activity", "comment", "reversal"}
    assert not ({"requirements", "scope", "budget", "estimates"} & set(config["permissions"]))

    browser = TestClient(app)
    connection = connect(browser, member)
    base = f"/api/collaboration/client/{connection}"
    shared = client.post(f"/api/projects/{pid}/questions", json={
        "text": "Who supplies the product copy?", "field": "content_ownership"}).json()
    private = client.post(f"/api/projects/{pid}/questions", json={
        "text": "What is the internal launch risk?", "field": "general"}).json()
    assert client.post(f"/api/projects/{pid}/questions/share", json={
        "question_ids": [shared["id"]]}).status_code == 200
    projection = browser.get(f"{base}/project").json()
    assert {row["id"] for row in projection["questions"]} == {shared["id"]}
    assert all(row["shared"] is True for row in projection["questions"])
    assert projection["requirements"] == []
    for hidden in ("budget", "estimates", "plan", "phases", "tasks"):
        assert hidden not in projection
    connections = browser.get("/api/client/projects").json()["projects"]
    assert next(row for row in connections if row["id"] == connection)["open_questions"] == 1

    with SessionLocal() as db:
        db.add_all([
            Requirement(project_id=pid, field="feature", title="Bakery catalogue",
                        value="Internal scope value", category="confirmed", quote="Bakery catalogue"),
            Requirement(project_id=pid, field="budget", title="Client budget",
                        value="Secret budget", category="confirmed", quote="Secret budget"),
        ])
        db.commit()

    captured = {}

    def provider(_prompt, payload, name, _schema, **kwargs):
        assert name in {"answer_suggestions", "answer_suggestion_review"}
        context = json.loads(payload)
        captured.update(context)
        return {"items": [{"question_id": question["question_id"], "why": "Clarifies this project decision.",
            "choices": [{"text": "Our team supplies the copy.", "tradeoff": "Copy is ready before build."},
                        {"text": "Please include copywriting separately.", "tradeoff": "Needs scope approval."}]}
            for question in context["questions"]]}

    with monkeypatch.context() as suggestion_mock:
        suggestion_mock.setattr(ai, "is_configured", lambda: True)
        suggestion_mock.setattr(ai, "_call_provider", provider)
        suggestions = browser.get(f"{base}/suggestions")
        assert suggestions.status_code == 200, suggestions.text
        items = suggestions.json()["items"]
        assert {row["question_id"] for row in items} == {shared["id"]}
        assert items[0]["alternatives"] == ["Our team supplies the copy.", "Please include copywriting separately."]
        assert {row["text"] for row in captured["questions"]} == {shared["text"]}
        assert captured["scope"] == []  # Internal requirements are not authorized client evidence.
        assert all("value" not in row and "quote" not in row for row in captured["scope"])
        specific = browser.get(f"{base}/suggestions", params={"question_id": private["id"]})
        assert specific.status_code == 404

    assert browser.post(f"{base}/reviews", json={
        "kind": "answer", "entity_id": private["id"], "body": "Private question answer"}).status_code == 404
    submitted = browser.post(f"{base}/reviews", json={
        "kind": "answer", "entity_id": shared["id"], "body": "Our team supplies the copy."})
    assert submitted.status_code == 201, submitted.text
    review_id = submitted.json()["id"]
    assert submitted.json()["status"] == "accepted"
    owner_reviews = client.get(f"{owner}/reviews").json()["items"]
    assert any(row["id"] == review_id and row["kind"] == "answer" for row in owner_reviews)
    assert browser.get(f"{base}/reviews").json()["items"][0]["status"] == "accepted"
    client_question = next(row for row in browser.get(f"{base}/project").json()["questions"]
                           if row["id"] == shared["id"])
    assert client_question["status"] == "answered" and client_question["answer_author"] == "Client"
    assert client_question["can_edit_answer"] is True
    answer_history = browser.get(f"{base}/questions/{shared['id']}/answer-history")
    assert answer_history.status_code == 200
    assert answer_history.json()["can_set"] is True
    assert len(answer_history.json()["items"]) == 1
    assert answer_history.json()["items"][0]["body"] == "Our team supplies the copy."
    assert answer_history.json()["items"][0]["current"] is True
    owner_question = next(row for row in client.get(f"/api/projects/{pid}").json()["questions"]
                          if row["id"] == shared["id"])
    assert owner_question["answer_author"] == "Client"
    assert "can_undo_answer" not in owner_question

    # The freelancer and a different client connection can see the answer but cannot undo it.
    assert client.post(f"{owner}/questions/{shared['id']}/undo").status_code == 403
    other_member = add_member(client, pid, "Other client", ["answer"])
    other_browser = TestClient(app)
    other_base = f"/api/collaboration/client/{connect(other_browser, other_member)}"
    other_question = next(row for row in other_browser.get(f"{other_base}/project").json()["questions"]
                          if row["id"] == shared["id"])
    assert other_question["answer_author"] == "Client" and "can_undo_answer" not in other_question
    assert other_question["can_edit_answer"] is False
    assert other_browser.get(f"{other_base}/questions/{shared['id']}/answer-history").json()["items"] == []
    assert other_browser.post(f"{other_base}/reviews", json={
        "kind": "answer", "entity_id": shared["id"], "body": "An answer from another client",
    }).status_code == 409
    assert other_browser.post(f"{other_base}/questions/{shared['id']}/undo").status_code == 409
    assert browser.post(f"{base}/questions/{shared['id']}/undo").status_code == 409
    preserved = next(row for row in browser.get(f"{base}/project").json()["questions"]
                     if row["id"] == shared["id"])
    assert preserved["status"] == "answered" and preserved["answer"] == "Our team supplies the copy."
    assert any(row["body"] == "Our team supplies the copy."
               for row in browser.get(f"{base}/reviews").json()["items"])
    from app.revision_models import ProjectRevision
    with SessionLocal() as db:
        revisions = db.scalars(select(ProjectRevision).where(ProjectRevision.project_id == pid)).all()
        answer_revision = next(row for row in revisions if row.operation == "client_answer")
        assert answer_revision.actor_name == "Client"
        assert not any(row.operation == "revert" for row in revisions)


def test_answer_permission_changes_apply_to_existing_client_connection(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = setup_project(client, "Permission updates")
    member = add_member(client, pid, "Client", ["brief"])
    question = client.post(f"/api/projects/{pid}/questions", json={
        "text": "Who will approve the final catalogue?", "field": "general",
    }).json()
    client.post(f"/api/projects/{pid}/questions/share", json={"question_ids": [question["id"]]})
    browser = TestClient(app)
    connection = connect(browser, member)
    base = f"/api/collaboration/client/{connection}"

    before = browser.get(f"{base}/project").json()
    assert "answer" not in before["permissions"]
    assert "questions" not in before

    changed = client.patch(f"/api/projects/{pid}/members/{member['member']['id']}", json={
        "name": "Client", "role": "", "permissions": ["answer", "brief"],
    })
    assert changed.status_code == 200, changed.text
    after = browser.get(f"{base}/project").json()
    assert "answer" in after["permissions"]
    assert [row["id"] for row in after["questions"]] == [question["id"]]
    summaries = browser.get("/api/client/projects").json()["projects"]
    assert next(row for row in summaries if row["id"] == connection)["open_questions"] == 1

    removed = client.patch(f"/api/projects/{pid}/members/{member['member']['id']}", json={
        "name": "Client", "role": "", "permissions": ["brief"],
    })
    assert removed.status_code == 200, removed.text
    revoked = browser.get(f"{base}/project").json()
    assert "answer" not in revoked["permissions"] and "questions" not in revoked
    assert browser.get(f"{base}/suggestions").status_code == 403


def test_client_answer_updates_requirements_brief_and_preserves_history(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = setup_project(client, "Accepted answer")
    owner = f"/api/collaboration/owner/{pid}"
    member = add_member(client, pid, "Writer", ["answer"])
    browser = TestClient(app)
    base = f"/api/collaboration/client/{connect(browser, member)}"
    question = client.post(f"/api/projects/{pid}/questions", json={
        "text": "Who provides the product descriptions?", "field": "content_ownership"}).json()
    client.post(f"/api/projects/{pid}/questions/share", json={"question_ids": [question["id"]]})
    with SessionLocal() as db:
        db.add(Requirement(project_id=pid, field="content_ownership", title="Content ownership",
                           value="Unclear", category="unclear", quote="Who writes content?"))
        db.commit()
        workspace.working_brief(db, db.get(Project, pid))
        db.commit()
    calls = []
    monkeypatch.setattr(jobs, "refresh_documents", lambda db, project: calls.append("documents"))
    monkeypatch.setattr(jobs, "refresh_existing_plan", lambda db, project, *args, **kwargs: calls.append("plan"))
    submission = browser.post(f"{base}/reviews", json={
        "kind": "answer", "entity_id": question["id"], "body": "Our team provides the product descriptions."})
    assert submission.status_code == 201, submission.text
    review_id = submission.json()["id"]
    assert submission.json()["status"] == "accepted"
    assert browser.post(f"{base}/reviews/{review_id}/decision", json={
        "decision": "accept", "confirmed": True}).status_code == 409
    assert calls == ["plan"]

    with SessionLocal() as db:
        stored = db.get(Project, pid)
        confirmed = [row for row in stored.requirements if row.status == "active" and row.category == "confirmed"]
        assert any(row.field == "content_ownership"
                   and row.value == "Our team provides the product descriptions." for row in confirmed)
        draft = workspace.working_brief(db, stored)
        assert draft.stale is False
        assert json.loads(draft.content)["content_ownership"] == "Our team provides the product descriptions."
    projection = browser.get(f"{base}/project").json()
    answered = projection["questions"][0]
    assert answered["status"] == "answered"
    assert answered["answer"] == "Our team provides the product descriptions."
    assert answered["answer_author"] == "Writer" and "can_undo_answer" not in answered
    assert browser.post(f"{base}/questions/{question['id']}/undo").status_code == 409
    with SessionLocal() as db:
        stored = db.get(Project, pid)
        assert any(row.field == "content_ownership" and row.category == "confirmed"
                   and row.status == "active" for row in stored.requirements)
    preserved = browser.get(f"{base}/project").json()["questions"][0]
    assert preserved["status"] == "answered" and preserved["answer"] and "can_undo_answer" not in preserved
    edited = browser.post(f"{base}/reviews", json={
        "kind": "answer", "entity_id": question["id"], "body": "The client team now provides the product descriptions.",
    })
    assert edited.status_code == 201, edited.text
    assert edited.json()["id"] != review_id
    updated = browser.get(f"{base}/project").json()["questions"][0]
    assert updated["answer"] == "The client team now provides the product descriptions."
    assert updated["can_edit_answer"] is True
    history = browser.get(f"{base}/questions/{question['id']}/answer-history").json()["items"]
    assert len(history) == 2
    assert {row["body"] for row in history} == {
        "Our team provides the product descriptions.",
        "The client team now provides the product descriptions.",
    }
    assert sum(row["current"] for row in history) == 1
    restored = browser.post(f"{base}/reviews", json={
        "kind": "answer", "entity_id": question["id"], "body": "Our team provides the product descriptions.",
    })
    assert restored.status_code == 201, restored.text
    assert restored.json()["id"] != edited.json()["id"]
    history = browser.get(f"{base}/questions/{question['id']}/answer-history").json()["items"]
    assert len(history) == 3
    assert sum(row["current"] for row in history) == 1
    assert sum(row["body"] == "Our team provides the product descriptions." for row in history) == 2


def test_progress_projection_is_read_only_and_respects_task_permission(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = setup_project(client, "Progress")
    timestamp = datetime.now(timezone.utc).isoformat()
    plan = {
        "version": 2,
        "sources": {},
        "phases": [{"id": "site", "title": "Build client website"}],
        "deliverables": [{"id": "d1", "title": "Public website", "source_ids": [],
                          "description": "Marketing pages", "acceptance_criteria": ["Pages load"]}],
        "tasks": [{"id": "t1", "title": "Implement homepage", "description": "Build homepage sections.",
                   "phase_id": "site", "deliverable_id": "d1", "priority": "high",
                   "source_ids": [], "dependencies": [],
                   "steps": [{"id": "s1", "title": "Design sections", "done": True},
                             {"id": "s2", "title": "Implement sections", "done": False}],
                   "done": False}],
        "generated_at": timestamp,
    }
    with SessionLocal() as db:
        project = db.get(Project, pid)
        project.plan_json = json.dumps(plan)
        db.commit()

    progress_only = add_member(client, pid, "Observer", ["progress"])
    with_tasks = add_member(client, pid, "Task reviewer", ["progress", "tasks"])
    observer = TestClient(app)
    reader = TestClient(app)
    observer_base = f"/api/collaboration/client/{connect(observer, progress_only)}"
    reader_base = f"/api/collaboration/client/{connect(reader, with_tasks)}"

    observed = observer.get(f"{observer_base}/project").json()
    assert observed["progress"] == 50
    assert observed["phases"][0]["title"] == "Build client website"
    assert observed["deliverables"][0]["title"] == "Public website"
    assert observed["plan"]["phases"] == observed["phases"]
    assert "tasks" not in observed["plan"] and "tasks" not in observed
    assert [row["id"] for row in observed["plan"]["deliverables"]] == ["d1"]

    detailed = reader.get(f"{reader_base}/project").json()
    assert [row["title"] for row in detailed["plan"]["tasks"]] == ["Implement homepage"]
    assert detailed["plan"]["tasks"][0]["steps"][1] == {
        "id": "s2", "title": "Implement sections", "done": False}
    assert reader.get(f"{reader_base}/group").status_code == 403
    # Clients have no route to mutate the planner or its authoritative data.
    assert reader.put(f"/api/projects/{pid}/planner", json={"plan": plan}).status_code == 404
    with SessionLocal() as db:
        assert json.loads(db.get(Project, pid).plan_json)["tasks"][0]["done"] is False


def test_my_activity_is_independent_of_full_group_activity(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = setup_project(client, "My Activity")
    owner = f"/api/collaboration/owner/{pid}"
    member = add_member(client, pid, "Contributor", ["scope", "requirements", "budget", "estimates", "reversal"])
    assert member["member"]["permissions"] == ["chat", "reversal"]
    browser = TestClient(app)
    base = f"/api/collaboration/client/{connect(browser, member)}"

    sent = browser.post(f"{base}/messages", json={
        "body": "Can we add a product catalogue?", "request_id": "my-activity-message-01"})
    assert sent.status_code == 201, sent.text
    proposal = browser.post(f"{base}/reviews", json={
        "kind": "scope", "body": "Add a product catalogue."})
    assert proposal.status_code == 201, proposal.text

    assert browser.get(f"{base}/activity").status_code == 403
    mine = browser.get(f"{base}/activity", params={"mine": "true"})
    assert mine.status_code == 200, mine.text
    kinds = {row["kind"] for row in mine.json()["items"]}
    assert "scope_submitted" in kinds
    assert not ({"message_sent", "member_joined"} & kinds)
    assert all(row["actor_id"] == member["member"]["id"] for row in mine.json()["items"])
    searched = browser.get(f"{base}/activity", params={"mine": "true", "q": "scope_submitted"})
    assert searched.status_code == 200 and len(searched.json()["items"]) == 1
    assert browser.get(f"{base}/activity", params={"mine": "true", "q": "no matching activity"}).json()["items"] == []
    group_search = client.get(f"{owner}/activity", params={"q": "Contributor"})
    assert any(row["name"] == "Contributor" for row in group_search.json()["items"])
    description_search = client.get(f"{owner}/activity", params={"q": "scope change"})
    assert any(row["kind"] == "scope_submitted" for row in description_search.json()["items"])
    assert browser.get(f"{base}/group").status_code == 200
    assert browser.get(f"{base}/messages").status_code == 200
    own_event = next(row for row in mine.json()["items"] if row["kind"] == "scope_submitted")
    assert browser.get(f"{base}/activity/{own_event['id']}/comments").status_code == 200
    assert client.post(f"/api/projects/{pid}/members", json={
        "name": "Dependent", "password": "client-workspace-password", "permissions": ["approve"]}).status_code == 422
    assert client.post(f"/api/projects/{pid}/members", json={
        "name": "Dependent", "password": "client-workspace-password", "permissions": ["comment"]}).status_code == 422
