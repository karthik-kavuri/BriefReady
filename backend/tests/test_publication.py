"""Real database boundaries for immutable rich publication and independent approvals."""
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from app.config import settings
from app.main import app
from app.db import SessionLocal
from app.collaboration_models import SharedBrief
from sqlalchemy import select
from conftest import ensure_account


def test_brief_history_returns_pages_in_newest_first_order(client):
    project_id = client.post("/api/projects", json={"name": "Long brief history"}).json()["id"]
    with SessionLocal() as db:
        db.add_all([
            SharedBrief(
                project_id=project_id,
                number=number,
                revision=f"revision-{number}",
                content=f"Brief revision {number}",
                approvers=[],
            )
            for number in range(1, 14)
        ])
        db.commit()

    url = f"/api/collaboration/owner/{project_id}/brief/history"
    first = client.get(url, params={"limit": 5})
    assert first.status_code == 200
    assert first.json()["total"] == 13
    assert first.json()["has_more"] is True
    assert [row["number"] for row in first.json()["items"]] == [13, 12, 11, 10, 9]

    second = client.get(url, params={"limit": 5, "offset": 5})
    assert [row["number"] for row in second.json()["items"]] == [8, 7, 6, 5, 4]
    assert second.json()["has_more"] is True

    last = client.get(url, params={"limit": 5, "offset": 10})
    assert [row["number"] for row in last.json()["items"]] == [3, 2, 1]
    assert last.json()["has_more"] is False


def test_exact_publication_survives_private_edits_and_new_revision_resets_approvals(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = client.post("/api/projects", json={"name": "Publication audit"}).json()["id"]
    owner = f"/api/collaboration/owner/{pid}"
    base = f"/api/projects/{pid}"
    client.post(owner + "/group", json={"name": "Review team"})
    viewers = []
    members = []
    for name in ("Reviewer one", "Reviewer two"):
        result = client.post(base + "/members", json={"name": name, "password": "publication-password",
            "permissions": ["brief", "approve", "request_revision"]}).json()
        browser = TestClient(app)
        ensure_account(browser, "client")
        connection = browser.post("/api/client/projects", json=result["credentials"]).json()["id"]
        members.append(result["member"]["id"])
        viewers.append((browser, f"/api/collaboration/client/{connection}"))
    document = {"type": "doc", "content": [
        {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Agreed scope"}]},
        {"type": "paragraph", "content": [{"type": "text", "text": "Exact manual content", "marks": [{"type": "bold"}]}]},
    ]}
    assert client.patch(base + "/brief", json={"sections": {"rich_document": document,
        "rich_document_text": "Agreed scope\nExact manual content"}}).status_code == 200
    draft = client.get(owner + "/brief/draft").json()
    published = client.post(owner + "/brief/publish", json={
        "revision": draft["revision"], "body": "This alternate body must be ignored.", "approvers": members})
    assert published.status_code == 200, published.text
    shared_id = published.json()["id"]
    for browser, api in viewers:
        brief = browser.get(api + "/project").json()["shared_brief"]
        assert brief["document"] == document
        assert "Exact manual content" in brief["body"]
        assert "alternate body" not in brief["body"]
        assert browser.post(api + "/reviews", json={"kind": "approval", "body": "Approved",
            "entity_id": shared_id, "revision": draft["revision"]}).status_code == 201
    for browser, api in viewers:
        summary = browser.get(api + "/project").json()["shared_brief"]
        assert summary["approved_count"] == 2 and summary["fully_approved"] is True
    newer = {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Private updated content"}]}]}
    # Saving while sharing is enabled syncs a new immutable revision.
    assert client.patch(base + "/brief", json={"sections": {"rich_document": newer},
        "base_revision": draft["revision"]}).status_code == 200
    for browser, api in viewers:
        brief = browser.get(api + "/project").json()["shared_brief"]
        assert brief["document"] == newer and brief["approvals"] == []
        assert brief["current"] and brief["my_status"] == "awaiting"
        # A stale approval for the previous revision is rejected.
        assert browser.post(api + "/reviews", json={"kind": "approval", "body": "Approved",
            "entity_id": shared_id, "revision": draft["revision"]}).status_code == 409
    # Publishing the old draft revision is fenced too.
    assert client.post(owner + "/brief/publish", json={"revision": draft["revision"]}).status_code == 409
    history = viewers[0][0].get(viewers[0][1] + "/brief/history").json()["items"]
    assert len(history) == 2
    assert len(next(row for row in history if row["id"] == shared_id)["approvals"]) == 2
    with SessionLocal() as db:
        saved = db.scalar(select(SharedBrief).where(SharedBrief.id == shared_id))
        assert saved.document == document
    assert any("publications" in row["sections"] for row in client.get(base + "/history").json())

def test_publish_normalizes_legacy_member_permissions(client, monkeypatch):
    from app.collaboration_models import ProjectMember
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = client.post("/api/projects", json={"name": "Legacy permissions"}).json()["id"]
    owner = f"/api/collaboration/owner/{pid}"
    base = f"/api/projects/{pid}"
    assert client.post(owner + "/group", json={"name": "Review team"}).status_code == 201
    approver = client.post(base + "/members", json={"name": "Legacy approver", "password": "publication-password",
        "permissions": ["brief", "approve"]}).json()["member"]
    bystander = client.post(base + "/members", json={"name": "Legacy bystander", "password": "publication-password",
        "permissions": ["chat"]}).json()["member"]
    with SessionLocal() as db:
        member = db.get(ProjectMember, approver["id"])
        member.permissions = ["requirements", "scope", "budget", "brief", "approve"]
        other = db.get(ProjectMember, bystander["id"])
        other.permissions = ["requirements", "scope"]
        db.commit()
    client.patch(base + "/brief", json={"sections": {"overview": "Shared scope"}})
    revision = client.get(owner + "/project").json()["brief_revision"]
    rejected = client.post(owner + "/brief/publish", json={
        "revision": revision, "approvers": [bystander["id"]]})
    assert rejected.status_code == 422
    published = client.post(owner + "/brief/publish", json={
        "revision": revision, "approvers": [approver["id"]]})
    assert published.status_code == 200, published.text
