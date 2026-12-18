"""Content history, inverse changes and authorization regressions."""
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app
from conftest import ensure_account


def test_revert_old_budget_change_preserves_new_project_name(client):
    project = client.post("/api/projects", json={"name": "Initial"}).json()["id"]
    base = f"/api/projects/{project}"
    history = f"{base}/history"
    client.put(f"{base}/budget", json={"budget_inr": "40000"})
    rows = client.get(history).json()
    budget = next(row for row in rows if "costs" in row["sections"])
    client.patch(base, json={"name": "New design"})
    preview = client.get(f"{history}/{budget['id']}/preview").json()
    assert not preview["conflicts"]
    response = client.post(f"{history}/{budget['id']}", json={
        "operation": "revert", "current_revision": preview["current_revision"],
        "reason": "Budget decision withdrawn", "confirmed": True,
    })
    assert response.status_code == 200, response.text
    current = client.get(base).json()
    assert current["name"] == "New design"
    assert current["budget_paise"] is None
    assert TestClient(app).get(history).status_code == 401
    assert client.post(f"{history}/{budget['id']}", json={
        "operation": "revert", "current_revision": response.json()["id"],
        "reason": "Duplicate", "confirmed": True,
    }).status_code == 409


def test_project_settings_are_not_tracked_and_project_history_cannot_restore_all_content(client):
    pid = client.post("/api/projects", json={"name": "Before"}).json()["id"]
    base = f"/api/projects/{pid}"
    client.patch(base, json={"name": "First", "client_name": "Client A"})
    after = client.get(f"{base}/history").json()
    assert all("project" not in row["sections"] for row in after)
    for row in after:
        detail = client.get(f"{base}/history/{row['id']}").json()
        assert all(change["section"] != "project" for change in detail["changes"])
    if after:
        preview = client.get(f"{base}/history/{after[0]['id']}/preview?operation=restore")
        assert preview.status_code == 409
    assert client.get(base).json()["name"] == "First"


def test_conflicting_field_is_blocked_and_historical_compare_works(client):
    pid = client.post("/api/projects", json={"name": "A"}).json()["id"]
    base = f"/api/projects/{pid}"
    client.put(base + "/budget", json={"budget_inr": 1000})
    b = next(row for row in client.get(base + "/history").json() if "costs" in row["sections"])
    client.put(base + "/budget", json={"budget_inr": 2000})
    c = next(row for row in client.get(base + "/history").json()
             if "costs" in row["sections"] and row["number"] > b["number"])
    preview = client.get(f"{base}/history/{b['id']}/preview").json()
    assert preview["conflicts"]
    comparison = client.get(f"{base}/history/{c['id']}?compare={b['id']}").json()
    assert any(change["section"] == "costs" and change["before"] == 100000
               and change["after"] == 200000 for change in comparison["changes"])


def test_project_audit_restore_is_scoped_to_section_history(client, monkeypatch):
    from cryptography.fernet import Fernet
    from app.config import settings
    from app.db import SessionLocal
    from app.models import BriefVersion
    from sqlalchemy import select
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = client.post("/api/projects", json={"name": "Preserved history"}).json()["id"]
    base = f"/api/projects/{pid}"
    client.post(f"/api/collaboration/owner/{pid}/group", json={"name": "Team"})
    member = client.post(base + "/members", json={"name": "A", "password": "a-long-password",
                                                  "permissions": ["chat"]}).json()
    original = client.get(base + "/history").json()[0]
    client.post(f"/api/collaboration/owner/{pid}/messages", json={
        "body": "Keep this message.", "request_id": "history-preservation-test"})
    client.post(base + "/brief/approve", json={"note": "Previous approval"})
    client.post(f"{base}/members/{member['member']['id']}/access", json={"action": "remove"})
    client.patch(base, json={"name": "Later"})
    preview = client.get(f"{base}/history/{original['id']}/preview?operation=restore")
    assert preview.status_code == 409
    result = client.post(f"{base}/history/{original['id']}", json={
        "operation": "restore", "reason": "Restore content", "confirmed": True,
        "current_revision": original["id"]})
    assert result.status_code == 409
    assert client.get(base).json()["name"] == "Later"
    assert client.get(base + "/members").json()["members"][0]["status"] == "removed"
    messages = client.get(f"/api/collaboration/owner/{pid}/messages").json()
    assert any(row["body"] == "Keep this message." for row in messages["items"])
    with SessionLocal() as db:
        briefs = db.scalars(select(BriefVersion).where(BriefVersion.project_id == pid)).all()
        assert any(row.status == "approved" for row in briefs)


def test_client_directly_reverts_own_answer_and_preserves_history(client, monkeypatch):
    from cryptography.fernet import Fernet
    from app.config import settings
    from app.db import SessionLocal
    from app.revision_models import ProjectRevision
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = client.post("/api/projects", json={"name": "Client reversal"}).json()["id"]
    base = f"/api/projects/{pid}"
    client.post(f"/api/collaboration/owner/{pid}/group", json={"name": "Team"})
    assigned = client.post(base + "/members", json={
        "name": "Reviewer", "password": "reviewer-password",
        "permissions": ["activity", "reversal", "answer"]}).json()
    browser = TestClient(app)
    ensure_account(browser, "client")
    connection = browser.post("/api/client/projects", json=assigned["credentials"]).json()["id"]
    shared = f"/api/collaboration/client/{connection}"
    question = client.post(base + "/questions", json={
        "text": "Who supplies the content?", "field": "content_ownership"}).json()
    client.post(base + "/questions/share", json={"question_ids": [question["id"]]})
    answer = browser.post(shared + "/reviews", json={
        "kind": "answer", "entity_id": question["id"], "body": "We supply all content."})
    assert answer.status_code == 201, answer.text
    with SessionLocal() as db:
        original = next(row for row in db.scalars(select(ProjectRevision).where(
            ProjectRevision.project_id == pid)).all() if row.operation == "client_answer")
        original_id = original.id
        original_actor = original.actor_id
    changes = browser.get(shared + "/changes").json()["items"]
    assert any(row["id"] == original_id and row["reversible"] for row in changes)
    assert any(row["id"] == original_id for row in browser.get(
        shared + "/changes", params={"q": "content_ownership"}).json()["items"])
    assert browser.get(shared + "/changes", params={"q": "no matching change"}).json()["items"] == []
    preview = browser.get(shared + f"/changes/{original_id}/preview")
    assert preview.status_code == 200 and preview.json()["changes"]
    other_member = client.post(base + "/members", json={
        "name": "Another client", "password": "another-client-password",
        "permissions": ["reversal"]}).json()
    other_browser = TestClient(app)
    ensure_account(other_browser, "client")
    other_connection = other_browser.post(
        "/api/client/projects", json=other_member["credentials"]).json()["id"]
    other_shared = f"/api/collaboration/client/{other_connection}"
    assert all(row["id"] != original_id for row in other_browser.get(other_shared + "/changes").json()["items"])
    assert other_browser.post(other_shared + f"/changes/{original_id}/revert", json={
        "current_revision": preview.json()["current_revision"], "confirmed": True}).status_code == 404
    assert browser.post(shared + f"/changes/{original_id}/revert", json={
        "current_revision": preview.json()["current_revision"], "confirmed": False}).status_code == 422
    reverted = browser.post(shared + f"/changes/{original_id}/revert", json={
        "current_revision": preview.json()["current_revision"], "confirmed": True})
    assert reverted.status_code == 200, reverted.text
    question_after = next(row for row in browser.get(shared + "/project").json()["questions"]
                          if row["id"] == question["id"])
    assert question_after["status"] == "open" and not question_after["answer"]
    assert any(row["id"] == answer.json()["id"] and row["status"] == "accepted"
               for row in browser.get(shared + "/reviews").json()["items"])
    assert browser.post(shared + f"/changes/{original_id}/revert", json={
        "current_revision": reverted.json()["revision_id"], "confirmed": True}).status_code == 409
    with SessionLocal() as db:
        revisions = db.scalars(select(ProjectRevision).where(ProjectRevision.project_id == pid)
                               .order_by(ProjectRevision.number)).all()
        inverse = next(row for row in revisions if row.original_id == original_id)
        assert inverse.operation == "revert" and inverse.actor_id == original_actor
    assert not any(row["kind"] == "version_reversal"
                   for row in client.get(f"/api/collaboration/owner/{pid}/reviews").json()["items"])


def test_client_personal_revert_blocks_completed_dependent_work(client, monkeypatch):
    import json
    from cryptography.fernet import Fernet
    from app.config import settings
    from app.db import SessionLocal
    from app.models import Project, Requirement
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = client.post("/api/projects", json={"name": "Protected client change"}).json()["id"]
    base = f"/api/projects/{pid}"
    client.post(f"/api/collaboration/owner/{pid}/group", json={"name": "Team"})
    member = client.post(base + "/members", json={
        "name": "Client", "password": "client-password",
        "permissions": ["answer", "reversal"]}).json()
    browser = TestClient(app)
    ensure_account(browser, "client")
    connection = browser.post("/api/client/projects", json=member["credentials"]).json()["id"]
    shared = f"/api/collaboration/client/{connection}"
    question = client.post(base + "/questions", json={
        "text": "Who supplies the product descriptions?", "field": "content_ownership"}).json()
    client.post(base + "/questions/share", json={"question_ids": [question["id"]]})
    answer = browser.post(shared + "/reviews", json={
        "kind": "answer", "entity_id": question["id"], "body": "Our team supplies the copy."})
    assert answer.status_code == 201, answer.text
    with SessionLocal() as db:
        requirement = db.scalar(select(Requirement).where(
            Requirement.project_id == pid, Requirement.field == "content_ownership",
            Requirement.category == "confirmed"))
        project = db.get(Project, pid)
        project.plan_json = json.dumps({
            "version": 1, "sources": {},
            "phases": [{"id": "copy-phase", "title": "Product copy"}],
            "deliverables": [{"id": "copy-deliverable", "title": "Product descriptions",
                              "source_ids": [requirement.id]}],
            "tasks": [{"id": "copy-task", "title": "Prepare product descriptions",
                       "description": "Write product descriptions.", "phase_id": "copy-phase",
                       "deliverable_id": "copy-deliverable", "priority": "medium",
                       "source_ids": [requirement.id], "dependencies": [], "steps": [
                           {"id": "copy-step", "title": "Complete copy", "done": True}],
                       "done": False, "manual": True, "manual_created": True,
                       "state": "ready", "archived": False}],
        })
        db.commit()
    original = next(row for row in browser.get(shared + "/changes").json()["items"]
                    if row["title"].startswith("Client answered"))
    preview = browser.get(shared + f"/changes/{original['id']}/preview")
    assert preview.status_code == 200 and "Prepare product descriptions" in preview.json()["completed_work"]
    response = browser.post(shared + f"/changes/{original['id']}/revert", json={
        "current_revision": preview.json()["current_revision"], "confirmed": True})
    assert response.status_code == 409
    assert "Completed work depends" in response.json()["detail"]


def test_project_audit_does_not_restore_plan_with_unrelated_content(client):
    import json
    from app.db import SessionLocal
    from app.models import Project, Requirement
    from test_round_three import proposed, task
    pid = client.post("/api/projects", json={"name": "Plan restore"}).json()["id"]
    base = f"/api/projects/{pid}"
    with SessionLocal() as db:
        requirement = Requirement(project_id=pid, title="Catalogue", field="feature",
                                  category="confirmed", quote="Build a catalogue.")
        db.add(requirement)
        db.flush()
        plan = proposed(task("catalogue", requirement.id)).model_dump()
        project = db.get(Project, pid)
        project.plan_json = json.dumps(plan)
        db.commit()
    original = client.get(base + "/history").json()[0]
    with SessionLocal() as db:
        project = db.get(Project, pid)
        plan = json.loads(project.plan_json)
        plan["tasks"][0]["done"] = True
        project.plan_json = json.dumps(plan)
        db.commit()
    completed = client.get(base + "/history").json()[0]
    preview = client.get(f"{base}/history/{original['id']}/preview?operation=restore")
    assert preview.status_code == 409
    assert client.post(f"{base}/history/{original['id']}", json={
        "operation": "restore", "reason": "Reopen implementation", "confirmed": True,
        "current_revision": original["id"]}).status_code == 409
    unchanged = client.get(base).json()["plan"]
    assert unchanged["tasks"][0]["done"]
    historical = client.get(f"{base}/history/{completed['id']}").json()
    assert any(change["section"] == "plan_tasks" and change["field"] == "done"
               and change["after"] is True for change in historical["changes"])
