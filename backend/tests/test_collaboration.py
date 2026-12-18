"""Round 3 collaboration integration tests with independent browser sessions."""
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
import pytest

from app.config import settings
from app.main import app
from app.services import ai
from conftest import ensure_account


def create(client, name):
    ensure_account(client, "freelancer")
    project = client.post("/api/projects", json={"name": name}).json()["id"]
    assert client.post(f"/api/collaboration/owner/{project}/group", json={"name": name}).status_code == 201
    return project


def add(owner, project, name, permissions):
    res = owner.post(f"/api/projects/{project}/members", json={
        "name": name, "password": "integration-password", "permissions": permissions,
    })
    assert res.status_code == 201, res.text
    return res.json()


def connect(browser, assigned, label="Personal label"):
    ensure_account(browser, "client")
    credentials = assigned["credentials"]
    assert browser.post("/api/client/verify", json=credentials).status_code == 200
    response = browser.post("/api/client/projects", json={**credentials, "project_label": label,
                                                         "freelancer_label": "Studio"})
    assert response.status_code == 200, response.text
    return response.json()["id"]


def test_connections_permissions_and_revocation(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    first = create(client, "First")
    external_owner = TestClient(app)
    second = create(external_owner, "Second")
    m1 = add(client, first, "Asha", ["chat", "activity"])
    m2 = add(external_owner, second, "Asha", ["progress"])
    assert m1["credentials"]["token"] != m2["credentials"]["token"]
    browser = TestClient(app)
    ensure_account(browser, "client")
    assert browser.get("/api/client/projects").json() == {"projects": []}
    c1 = connect(browser, m1)
    c2 = connect(browser, m2, "Another project")
    assert connect(browser, m1) == c1
    assert len(browser.get("/api/client/projects").json()["projects"]) == 2
    assert browser.get(f"/api/projects/{first}").status_code == 403
    assert browser.get(f"/api/collaboration/client/{c2}/messages").status_code == 403
    assert TestClient(app).get(f"/api/collaboration/client/{c1}/project").status_code == 401
    progress = browser.get(f"/api/collaboration/client/{c2}/project").json()
    assert "progress" in progress and "deliverables" in progress
    directory = client.get(f"/api/projects/{first}/members").json()
    assert not {"credentials", "token", "password"} & directory["members"][0].keys()
    member = m1["member"]["id"]
    assert client.post(f"/api/projects/{first}/members/{member}/credentials",
                       json={"owner_password": "test-account-password-123"}).json() == m1["credentials"]
    assert browser.post(f"/api/projects/{first}/members/{member}/credentials").status_code == 403
    assert client.post(f"/api/projects/{first}/members/{member}/access", json={"action": "suspend"}).status_code == 200
    assert browser.get(f"/api/collaboration/client/{c1}/project").status_code == 403
    assert browser.get(f"/api/collaboration/client/{c2}/project").status_code == 200
    assert client.post(f"/api/projects/{first}/members/{member}/access", json={"action": "restore"}).status_code == 200
    assert connect(browser, m1) == c1
    rotated = client.post(f"/api/projects/{first}/members/{member}/access", json={"action": "rotate"}).json()
    assert browser.post("/api/client/verify", json=m1["credentials"]).status_code == 401
    assert browser.get(f"/api/collaboration/client/{c1}/project").status_code == 403
    assert connect(browser, rotated) == c1
    assert browser.delete(f"/api/client/projects/{c1}").status_code == 204
    assert client.get(f"/api/projects/{first}").json()["name"] == "First"


def test_shared_messages_comment_isolation_and_approval_revision(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = create(client, "Collaboration")
    owner = f"/api/collaboration/owner/{pid}"
    editors = ["chat", "activity", "comment", "brief", "approve", "requirements", "answer"]
    m1 = add(client, pid, "Arjun", editors)
    m2 = add(client, pid, "Samira", editors)
    agent1, agent2 = TestClient(app), TestClient(app)
    one = f"/api/collaboration/client/{connect(agent1, m1)}"
    two = f"/api/collaboration/client/{connect(agent2, m2)}"
    payload = {"body": "Can we preview the catalog?", "request_id": "identical-request-id"}
    first = agent1.post(f"{one}/messages", json=payload)
    assert first.status_code == 201, first.text
    assert agent1.post(f"{one}/messages", json=payload).json()["id"] == first.json()["id"]
    client_messages = agent2.get(f"{two}/messages").json()["items"]
    assert [row["body"] for row in client_messages if not row["system"]] == [payload["body"]]
    assert client.patch(f"/api/projects/{pid}/brief", json={"sections": {"overview": "Draft one"}}).status_code == 200
    revision = client.get(f"{owner}/project").json()["brief_revision"]
    brief = client.post(f"{owner}/brief/publish", json={"revision": revision, "body": "Shared scope version one",
                                                       "approvers": [m1["member"]["id"]]}).json()["id"]
    event = client.get(f"{owner}/activity").json()["items"][0]
    assert event["kind"] == "brief_shared"
    path = f"/activity/{event['id']}/comments"
    response = agent1.post(one + path, json={"body": "Yes, please include mobile."})
    assert response.status_code == 201, response.text
    comment = response.json()["id"]
    assert agent2.patch(f"{two}{path}/{comment}", json={"body": "edited"}).status_code == 404
    assert agent1.patch(f"{one}{path}/{comment}", json={"body": "Also test tablet."}).json()["edited"]
    assert agent2.get(two + path).json()["items"][0]["body"] == "Also test tablet."
    assert agent1.get(f"{one}/activity?mine=true").json()["items"]
    approval = {"kind": "approval", "body": "Approved.", "entity_id": brief, "revision": revision}
    # Both active members with brief + approve permissions are designated
    # approvers for the live revision, regardless of the legacy approver list.
    assert agent2.post(f"{two}/reviews", json=approval).status_code == 201
    assert agent1.post(f"{one}/reviews", json=approval).status_code == 201
    assert agent1.get(f"{one}/project").json()["shared_brief"]["approved_count"] == 2
    assert client.patch(f"/api/projects/{pid}/brief", json={"sections": {"overview": "Draft two"}}).status_code == 200
    published = agent1.get(f"{one}/project").json()["shared_brief"]
    assert published["current"] and not published["unpublished_changes"]
    assert published["approvals"] == [] and published["my_status"] == "awaiting"
    # The previous revision's approval cannot be reused for the new revision.
    assert agent1.post(f"{one}/reviews", json=approval).status_code == 409
    current_approval = {**approval, "entity_id": published["id"], "revision": published["revision"]}
    assert agent1.post(f"{one}/reviews", json=current_approval).status_code == 201
    assert "estimates" not in agent1.get(f"{one}/project").json()


def test_approvals_are_activity_only_and_unread_cursors_cover_messages_and_comments(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = create(client, "Unread collaboration")
    owner = f"/api/collaboration/owner/{pid}"
    permissions = ["chat", "activity", "comment", "brief", "approve"]
    first_member = add(client, pid, "Asha", permissions)
    second_member = add(client, pid, "Milan", permissions)
    first_client, second_client = TestClient(app), TestClient(app)
    first = f"/api/collaboration/client/{connect(first_client, first_member)}"
    second = f"/api/collaboration/client/{connect(second_client, second_member)}"

    for api, browser in ((owner, client), (first, first_client), (second, second_client)):
        assert browser.get(f"{api}/unread").json() == {"chat": 0, "activity": 0}

    sent = first_client.post(f"{first}/messages", json={
        "body": "Please review the latest change.", "request_id": "unread-message-0001",
    })
    assert sent.status_code == 201, sent.text
    assert first_client.get(f"{first}/unread").json()["chat"] == 0
    assert second_client.get(f"{second}/unread").json()["chat"] == 1
    assert client.get(f"{owner}/unread").json()["chat"] == 1
    assert second_client.post(f"{second}/read-state", json={"stream": "chat"}).status_code == 204
    assert second_client.get(f"{second}/unread").json()["chat"] == 0

    assert client.patch(f"/api/projects/{pid}/brief", json={
        "sections": {"overview": "Draft for client approval"},
    }).status_code == 200
    revision = client.get(f"{owner}/project").json()["brief_revision"]
    published = client.post(f"{owner}/brief/publish", json={"revision": revision}).json()
    for api, browser in ((owner, client), (first, first_client), (second, second_client)):
        assert browser.post(f"{api}/read-state", json={"stream": "activity"}).status_code == 204
        assert browser.post(f"{api}/read-state", json={"stream": "chat"}).status_code == 204

    before_approval = {row["id"] for row in first_client.get(f"{first}/messages").json()["items"]}
    approval = first_client.post(f"{first}/reviews", json={
        "kind": "approval", "body": "Approved this version.",
        "entity_id": published["id"], "revision": revision,
    })
    assert approval.status_code == 201, approval.text
    after_approval = first_client.get(f"{first}/messages").json()["items"]
    assert {row["id"] for row in after_approval} == before_approval
    assert not any("Approved this version" in row["body"] for row in after_approval)

    owner_events = client.get(f"{owner}/activity").json()["items"]
    approval_event = next(row for row in owner_events if row["kind"] == "approval_submitted")
    assert second_client.get(f"{second}/unread").json() == {"chat": 0, "activity": 1}
    assert first_client.get(f"{first}/unread").json()["activity"] == 0
    assert client.get(f"{owner}/unread").json()["activity"] == 1

    comment = first_client.post(f"{first}/activity/{approval_event['id']}/comments", json={
        "body": "Please review this approval record.",
    })
    assert comment.status_code == 201, comment.text
    assert second_client.get(f"{second}/unread").json()["activity"] == 2
    assert second_client.post(f"{second}/read-state", json={"stream": "activity"}).status_code == 204
    assert second_client.get(f"{second}/unread").json()["activity"] == 0


def test_section_unread_tracks_shared_briefs_and_recipient_questions(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = create(client, "Section notifications")
    owner = f"/api/collaboration/owner/{pid}"
    permissions = ["answer", "brief", "approve"]
    first_member = add(client, pid, "Asha", permissions)
    second_member = add(client, pid, "Samira", permissions)
    first_browser, second_browser = TestClient(app), TestClient(app)
    first = f"/api/collaboration/client/{connect(first_browser, first_member)}"
    second = f"/api/collaboration/client/{connect(second_browser, second_member)}"

    assert client.get(f"{owner}/notifications").json()["brief_history"] == 0
    assert first_browser.get(f"{first}/notifications").json()["questions"] == 0
    assert first_browser.get(f"{first}/notifications").json()["brief"] == 0
    assert first_browser.get(f"{first}/notifications").json()["brief_history"] == 0
    assert first_browser.get(f"{first}/notifications").json()["brief_approvals"] == 0
    assert second_browser.get(f"{second}/notifications").json()["questions"] == 0

    question = client.post(f"/api/projects/{pid}/questions", json={
        "text": "Which audience should this feature support?",
        "field": "feature",
    })
    assert question.status_code == 201, question.text
    shared = client.post(f"/api/projects/{pid}/questions/share", json={
        "question_ids": [question.json()["id"]],
        "shared": True,
        "member_ids": [first_member["member"]["id"]],
    })
    assert shared.status_code == 200, shared.text
    assert first_browser.get(f"{first}/notifications").json()["questions"] == 1
    assert second_browser.get(f"{second}/notifications").json()["questions"] == 0
    assert first_browser.post(f"{first}/notifications/read-state", json={
        "section": "questions",
    }).status_code == 204
    assert first_browser.get(f"{first}/notifications").json()["questions"] == 0

    assert client.patch(f"/api/projects/{pid}/brief", json={
        "sections": {"overview": "Draft for review"},
    }).status_code == 200
    revision = client.get(f"{owner}/project").json()["brief_revision"]
    published = client.post(f"{owner}/brief/publish", json={
        "revision": revision, "body": "A newly shared brief",
    })
    assert published.status_code == 200, published.text
    assert first_browser.get(f"{first}/notifications").json()["brief"] == 1
    assert second_browser.get(f"{second}/notifications").json()["brief"] == 1
    assert first_browser.get(f"{first}/notifications").json()["brief_history"] == 1
    assert first_browser.get(f"{first}/notifications").json()["brief_approvals"] == 0
    assert first_browser.post(f"{first}/notifications/read-state", json={
        "section": "brief",
    }).status_code == 204
    assert first_browser.get(f"{first}/notifications").json()["brief"] == 0
    assert first_browser.post(f"{first}/notifications/read-state", json={
        "section": "brief_history",
    }).status_code == 204
    assert first_browser.get(f"{first}/notifications").json()["brief_history"] == 0

    approved = first_browser.post(f"{first}/reviews", json={
        "kind": "approval", "body": "Approved", "entity_id": published.json()["id"], "revision": revision,
    })
    assert approved.status_code == 201, approved.text
    assert client.get(f"{owner}/notifications").json()["brief_approvals"] == 1
    assert client.get(f"{owner}/notifications").json()["brief_history"] == 1
    assert client.post(f"{owner}/notifications/read-state", json={
        "section": "brief_approvals",
    }).status_code == 204
    assert client.get(f"{owner}/notifications").json()["brief_approvals"] == 0


@pytest.mark.parametrize("require_approval", [False, True])
def test_selected_discussion_and_direct_personal_reversal(client, monkeypatch, require_approval):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = create(client, "Reversal")
    owner = f"/api/collaboration/owner/{pid}"
    member = add(client, pid, "Meera", ["requirements", "scope", "activity", "reversal", "brief", "approve"])
    user = TestClient(app)
    base = f"/api/collaboration/client/{connect(user, member)}"
    body = "Add a product catalog to the project."
    proposal = user.post(f"{base}/reviews", json={"kind": "scope", "body": body}).json()["id"]
    def proposed_scope(_prompt, _payload, name, _schema, **kwargs):
        if name == "scope_reconciliation":
            return {"decisions": [{"finding_id": "F1", "feature_name": "Product catalog",
                                    "change_type": "add", "requirement_id": ""}]}
        return {"findings": [{"source_id": proposal, "quote": "product catalog", "title": "Product catalog",
                             "kind": "add", "description": "Add a product catalog."}]}
    monkeypatch.setattr(ai, "_call_provider", proposed_scope)
    narrowed = client.post(f"{owner}/analyze", json={"reviews": [proposal]})
    assert narrowed.status_code == 200, narrowed.text
    scope = narrowed.json()["scope_proposals"][0]
    assert not user.get(f"{base}/project").json()["requirements"]
    decision = client.post(f"/api/scope-changes/{scope}/decision", json={"decision": "yes"})
    assert decision.status_code == 200, decision.text
    assert user.get(f"{base}/reviews/{proposal}").json()["status"] == "accepted"
    if require_approval:
        revision = client.get(f"{owner}/project").json()["brief_revision"]
        shared = client.post(f"{owner}/brief/publish", json={
            "body": "Build a product catalog.", "revision": revision, "approvers": [member["member"]["id"]],
        })
        assert shared.status_code == 200, shared.text
    assert user.post(f"{base}/reviews", json={
        "kind": "reversal", "entity_id": proposal, "body": "Postpone catalog."}).status_code == 409
    changes = user.get(f"{base}/changes").json()["items"]
    original = next(row for row in changes if "scope_changes" in row["sections"])
    preview = user.get(f"{base}/changes/{original['id']}/preview")
    assert preview.status_code == 200, preview.text
    if require_approval:
        assert preview.json()["contract_conflicts"]
        outcome = user.post(f"{base}/changes/{original['id']}/revert", json={
            "current_revision": preview.json()["current_revision"], "confirmed": True})
        assert outcome.status_code == 409
    else:
        assert not preview.json()["conflicts"]
        outcome = user.post(f"{base}/changes/{original['id']}/revert", json={
            "current_revision": preview.json()["current_revision"], "confirmed": True})
        assert outcome.status_code == 200, outcome.text
    project = client.get(f"/api/projects/{pid}").json()
    if not require_approval:
        assert not any(row["title"] == "Product catalog" and row["category"] == "confirmed"
                       for row in project["requirements"])
        from app.db import SessionLocal
        from app.models import ScopeChange
        with SessionLocal() as db:
            assert not db.query(ScopeChange).filter(
                ScopeChange.project_id == pid, ScopeChange.applied.is_(True),
                ScopeChange.decision == "yes").count()
    assert not any(row["kind"] == "reversal" for row in client.get(f"{owner}/reviews").json()["items"])


def test_freelancer_account_persists_projects_and_preserves_client_isolation(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    guest = TestClient(app)
    account = ensure_account(guest, "freelancer")
    pid = create(guest, "Claimed from guest")
    assert guest.get(f"/api/projects/{pid}").status_code == 200
    other = TestClient(app)
    assert other.post("/api/account/freelancer/login", json={"email": account["email"], "password": "wrong"}).status_code == 401
    assert other.post("/api/account/freelancer/login", json={"email": account["email"],
        "password": "test-account-password-123"}).status_code == 200
    assert other.get(f"/api/projects/{pid}").status_code == 200
    member = add(guest, pid, "Stakeholder", ["chat"])
    reveal = f"/api/projects/{pid}/members/{member['member']['id']}/credentials"
    assert other.post(reveal).status_code == 401
    assert other.post(reveal, json={"owner_password": "test-account-password-123"}).status_code == 200
    assert other.delete("/api/account/session").status_code == 204
    assert other.get(f"/api/projects/{pid}").status_code == 401
    assert guest.get(f"/api/projects/{pid}").status_code == 200


def test_owner_creates_group_before_members_and_messages(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    project = client.post("/api/projects", json={"name": "New project"}).json()["id"]
    group = f"/api/collaboration/owner/{project}/group"
    members = f"/api/projects/{project}/members"
    assert client.get(group).json() == {"created": False, "suggested_name": "New project"}
    assert client.get(group.replace("/group", "/messages")).status_code == 409
    member = {"name": "Test client", "password": "integration-password", "permissions": ["chat"]}
    assert client.post(members, json=member).status_code == 409
    assert client.post(group, json={"name": " "}).status_code == 422
    assert TestClient(app).post(group, json={"name": "Unauthorized"}).status_code == 401
    created = client.post(group, json={"name": " Studio launch ", "description": " Launch updates "})
    assert created.status_code == 201
    assert created.json()["count"] == 1
    owner_api = f"/api/collaboration/owner/{project}"
    group_messages = client.get(f"{owner_api}/messages").json()["items"]
    assert not any(row["system"] and 'Created the project group "Studio launch".' == row["body"]
                   for row in group_messages)
    assert client.get(f"{owner_api}/activity").json()["items"] == []
    assert client.get(f"{owner_api}/activity", params={"kind": "group_created"}).json()["items"] == []
    assert client.post(group, json={"name": "Duplicate"}).status_code == 409
    assigned = client.post(members, json=member)
    assert assigned.status_code == 201
    browser = TestClient(app)
    ensure_account(browser, "client")
    connection = browser.post("/api/client/projects", json=assigned.json()["credentials"])
    assert connection.status_code == 200, connection.text
    assert connection.json()["name"] == "New project"
    client_group = f"/api/collaboration/client/{connection.json()['id']}/group"
    assert browser.post(client_group, json={"name": "Unauthorized rename"}).status_code == 403
    result = browser.get(client_group).json()
    assert (result["name"], result["description"], result["count"]) == ("Studio launch", "Launch updates", 2)
    messages = f"/api/collaboration/client/{connection.json()['id']}/messages"
    sent = browser.post(messages, json={"body": "Hello from the client.", "request_id": "client-chat-test"})
    assert sent.status_code == 201, sent.text
    client_messages = browser.get(messages).json()["items"]
    assert any(not row["system"] and row["body"] == "Hello from the client." for row in client_messages)
    assert [row["body"] for row in client_messages if row["system"]] == ["Joined the project group."]
    from sqlalchemy import select
    from app.collaboration_models import ProjectActivity, ProjectMessage
    from app.db import SessionLocal
    from app.models import Project
    from app.services import collaboration as collab

    # Old installations mirrored project activity into messages. Hide those
    # rows from both participants and unread counts without deleting the audit.
    assert client.post(f"{owner_api}/read-state", json={"stream": "chat"}).status_code == 204
    assert browser.post(messages.replace("/messages", "/read-state"), json={"stream": "chat"}).status_code == 204
    with SessionLocal() as db:
        project_row = db.get(Project, project)
        actor = collab.owner_actor(project_row, db)
        activity = collab.record(db, project_row, actor, "task_progress", "Updated the delivery task.")
        assert not any(isinstance(row, ProjectMessage) for row in db.new)
        db.add(ProjectMessage(project_id=project, actor_id=collab.SYSTEM_MESSAGE_ACTOR_ID,
                              actor_name=actor.name, actor_role="Project update",
                              request_id=activity.id, body=activity.description))
        db.commit()
        assert db.get(ProjectActivity, activity.id) is not None
        assert db.scalar(select(ProjectMessage).where(ProjectMessage.request_id == activity.id)) is not None
    assert client.get(f"{owner_api}/messages", params={"q": "delivery task"}).json()["items"] == []
    assert browser.get(messages, params={"q": "delivery task"}).json()["items"] == []
    assert client.get(f"{owner_api}/unread").json()["chat"] == 0
    assert browser.get(messages.replace("/messages", "/unread")).json()["chat"] == 0
    activity_kinds = {row["kind"] for row in client.get(f"{owner_api}/activity").json()["items"]}
    assert "task_progress" in activity_kinds
    assert not ({"group_created", "member_added", "member_joined", "message_sent"} & activity_kinds)

    removed = client.post(f"{members}/{assigned.json()['member']['id']}/access", json={"action": "remove"})
    assert removed.status_code == 200
    assert not any(row["system"] and row["body"] == "Removed Test client from the project group."
                   for row in client.get(f"{owner_api}/messages").json()["items"])
    assert not any(row["kind"] == "member_remove" for row in client.get(f"{owner_api}/activity").json()["items"])


def test_group_messages_support_replies_and_shared_reactions(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    project = create(client, "Client review")
    owner = f"/api/collaboration/owner/{project}"
    assigned = add(client, project, "Reviewer", ["chat"])
    browser = TestClient(app)
    member = f"/api/collaboration/client/{connect(browser, assigned)}"

    original = client.post(f"{owner}/messages", json={
        "body": "Please review the new layout.", "request_id": "owner-message-001",
    })
    assert original.status_code == 201, original.text
    reply = browser.post(f"{member}/messages", json={
        "body": "I'll take a look today.", "request_id": "client-reply-001",
        "reply_to_id": original.json()["id"],
    })
    assert reply.status_code == 201, reply.text
    assert reply.json()["reply_to"] == {
        "id": original.json()["id"], "name": original.json()["name"], "body": original.json()["body"],
    }

    reaction_url = f"{member}/messages/{original.json()['id']}/reactions"
    reacted = browser.post(reaction_url, json={"emoji": "👍"})
    assert reacted.status_code == 200, reacted.text
    assert reacted.json()["reactions"] == [{"emoji": "👍", "count": 1, "mine": True}]
    owner_messages = {row["id"]: row for row in client.get(f"{owner}/messages").json()["items"]}
    assert owner_messages[original.json()["id"]]["reactions"] == [{"emoji": "👍", "count": 1, "mine": False}]
    assert browser.post(reaction_url, json={"emoji": "👍"}).json()["reactions"] == []

    other_owner = TestClient(app)
    other_project = create(other_owner, "Unrelated project")
    foreign = other_owner.post(f"/api/collaboration/owner/{other_project}/messages", json={
        "body": "Private message.", "request_id": "foreign-message-001",
    })
    assert foreign.status_code == 201
    assert browser.post(f"{member}/messages", json={
        "body": "Cross-project reply.", "request_id": "foreign-reply-001",
        "reply_to_id": foreign.json()["id"],
    }).status_code == 404


def test_owner_can_prefill_one_open_question_before_group_creation(client, monkeypatch):
    import json

    project = client.post("/api/projects", json={"name": "Bookshop checkout"}).json()["id"]
    base = f"/api/projects/{project}"
    questions = [client.post(f"{base}/questions", json={"text": text}).json() for text in (
        "How should customers pay for orders?", "Who supplies the product photos?"
    )]
    selected = questions[0]["id"]
    endpoint = f"/api/collaboration/owner/{project}/suggestions"
    calls = []

    def suggest(_prompt, payload, name, _schema, **kwargs):
        assert name in {"answer_suggestions", "answer_suggestion_review"}
        context = json.loads(payload)
        assert context["project"] == "Bookshop checkout"
        assert [row["text"] for row in context["questions"]] == [questions[0]["text"]]
        calls.append(name)
        return {"items": [{
            "question_id": "Q1", "why": "The choice determines the checkout workflow.",
            "choices": [{"text": "We’ll take payment on delivery.", "tradeoff": "No gateway is needed."},
                        {"text": "We prefer payment on collection.", "tradeoff": "Orders must be collected."}],
        }]}

    monkeypatch.setattr(ai, "_call_provider", suggest)
    assert TestClient(app).get(endpoint, params={"question_id": selected}).status_code == 401
    assert client.get(endpoint, params={"question_id": "other-project"}).status_code == 404
    response = client.get(endpoint, params={"question_id": selected})
    assert response.status_code == 200
    [draft] = response.json()["items"]
    assert draft["question_id"] == selected
    assert len(draft["alternatives"]) == 2
    assert client.get(endpoint, params={"question_id": selected}).json() == response.json()
    assert calls == ["answer_suggestions", "answer_suggestion_review"]
    assert all(row["status"] == "open" and not row["answer"] for row in client.get(base).json()["questions"])


def test_last_connection_leave_is_system_chat_and_hidden_audit(client, monkeypatch):
    from sqlalchemy import select
    from app.collaboration_models import ProjectActivity
    from app.db import SessionLocal

    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = create(client, "Departures")
    owner = f"/api/collaboration/owner/{pid}"
    member = add(client, pid, "Leaving client", ["chat", "activity", "comment"])
    first, second = TestClient(app), TestClient(app)
    first_connection = connect(first, member)
    second_connection = connect(second, member)

    assert first.delete(f"/api/client/projects/{first_connection}").status_code == 204
    messages = client.get(f"{owner}/messages").json()["items"]
    assert not any(row["body"] == "Left the project group." for row in messages)
    assert second.delete(f"/api/client/projects/{second_connection}").status_code == 204
    messages = client.get(f"{owner}/messages").json()["items"]
    left = [row for row in messages if row["system"] and row["body"] == "Left the project group."]
    assert len(left) == 1
    assert not any(row["kind"] == "member_left" for row in client.get(f"{owner}/activity").json()["items"])
    assert client.get(f"{owner}/activity", params={"kind": "member_left"}).json()["items"] == []
    with SessionLocal() as db:
        audit = db.scalars(select(ProjectActivity).where(
            ProjectActivity.project_id == pid, ProjectActivity.kind == "member_left")).all()
        assert len(audit) == 1
        row_id = audit[0].id
    assert client.get(f"{owner}/activity/{row_id}/comments").status_code == 404

    signing_out = add(client, pid, "Signing out client", ["chat"])
    browser = TestClient(app)
    connect(browser, signing_out)
    assert browser.delete("/api/account/session").status_code == 204
    messages = client.get(f"{owner}/messages").json()["items"]
    assert sum(row["system"] and row["body"] == "Left the project group." for row in messages) == 1
    with SessionLocal() as db:
        assert len(db.scalars(select(ProjectActivity).where(
            ProjectActivity.project_id == pid, ProjectActivity.kind == "member_left")).all()) == 1


def test_routine_events_stay_audited_but_hidden_from_activity_summaries_and_ai(client, monkeypatch):
    from sqlalchemy import select
    from app.collaboration_models import ProjectActivity
    from app.db import SessionLocal
    from app.models import Project
    from app.services import collaboration, suggestion_context

    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = create(client, "Visible activity")
    owner = f"/api/collaboration/owner/{pid}"
    member = add(client, pid, "Contributor", ["chat", "activity", "comment"])
    browser = TestClient(app)
    connection = connect(browser, member)
    base = f"/api/collaboration/client/{connection}"

    proposal = browser.post(f"{base}/reviews", json={
        "kind": "scope", "body": "Add a product catalogue."})
    assert proposal.status_code == 201, proposal.text
    updated = client.patch(f"/api/projects/{pid}/members/{member['member']['id']}", json={
        "name": member["member"]["name"], "role": "Reviewer",
        "permissions": member["member"]["permissions"]})
    assert updated.status_code == 200, updated.text
    sent = browser.post(f"{base}/messages", json={
        "body": "Routine chat after submission.", "request_id": "routine-chat-0001"})
    assert sent.status_code == 201, sent.text

    routine = {"group_created", "member_added", "member_joined", "member_updated",
               "member_remove", "member_left", "message_sent", "suggestion_reviewed"}
    owner_items = client.get(f"{owner}/activity").json()["items"]
    assert "scope_submitted" in {row["kind"] for row in owner_items}
    assert not (routine & {row["kind"] for row in owner_items})
    client_items = browser.get(f"{base}/activity").json()["items"]
    assert "scope_submitted" in {row["kind"] for row in client_items}
    assert not (routine & {row["kind"] for row in client_items})
    mine_items = browser.get(f"{base}/activity", params={"mine": "true"}).json()["items"]
    assert "scope_submitted" in {row["kind"] for row in mine_items}
    assert not (routine & {row["kind"] for row in mine_items})

    summary = next(row for row in browser.get("/api/client/projects").json()["projects"]
                   if row["id"] == connection)
    assert summary["latest_activity"] == "Proposed a scope change."
    detail = client.get(f"/api/projects/{pid}/members/{member['member']['id']}").json()
    assert [row["description"] for row in detail["recent_activity"]] == ["Proposed a scope change."]

    with SessionLocal() as db:
        audit_kinds = {row.kind for row in db.scalars(select(ProjectActivity).where(
            ProjectActivity.project_id == pid)).all()}
        assert {"member_added", "member_joined", "member_updated",
                "message_sent", "scope_submitted"} <= audit_kinds
        assert "group_created" not in audit_kinds
        project = db.get(Project, pid)
        snapshot = suggestion_context.build(db, project, collaboration.owner_actor(project, db))
        evidence_kinds = {row["kind"] for row in snapshot["data"]["activity"]}
        assert "scope_submitted" in evidence_kinds
        assert not (routine & evidence_kinds)


def test_reading_an_unchanged_cursor_does_not_emit_a_live_refresh(client, monkeypatch):
    from app import events

    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = create(client, "Read cursor events")
    owner = f"/api/collaboration/owner/{pid}"
    member = add(client, pid, "Reader", ["chat", "answer"])
    browser = TestClient(app)
    api = f"/api/collaboration/client/{connect(browser, member)}"
    assert browser.get(f"{api}/unread").status_code == 200
    assert browser.get(f"{api}/notifications").status_code == 200
    assert client.post(f"{owner}/messages", json={
        "body": "One unread message.", "request_id": "cursor-refresh-test",
    }).status_code == 201
    question = client.post(f"/api/projects/{pid}/questions", json={"text": "Who writes the copy?"}).json()
    assert client.post(f"/api/projects/{pid}/questions/share", json={"question_ids": [question["id"]]}).status_code == 200

    refreshes = []
    monkeypatch.setattr(events, "publish", lambda: refreshes.append("refresh"))
    for _ in range(2):
        assert browser.post(f"{api}/read-state", json={"stream": "chat"}).status_code == 204
    assert refreshes == ["refresh"]
    assert browser.get(f"{api}/unread").json()["chat"] == 0

    for _ in range(2):
        assert browser.post(f"{api}/notifications/read-state", json={"section": "questions"}).status_code == 204
    assert refreshes == ["refresh", "refresh"]
    assert browser.get(f"{api}/notifications").json()["questions"] == 0
