"""Unified live project brief: revisions, per-client approvals and privacy."""
import json

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.collaboration_models import ProjectMember, SharedBrief
from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import PricingFeature, Project, Question, Requirement
from app.services import ai, live_brief, workspace
from conftest import ensure_account


def setup(client, name="Live brief"):
    pid = client.post("/api/projects", json={"name": name}).json()["id"]
    assert client.post(f"/api/collaboration/owner/{pid}/group", json={"name": name}).status_code == 201
    return pid


def add_member(client, pid, name, permissions):
    response = client.post(f"/api/projects/{pid}/members", json={
        "name": name, "password": "live-brief-password", "permissions": permissions})
    assert response.status_code == 201, response.text
    return response.json()


def connect(browser, member):
    ensure_account(browser, "client")
    response = browser.post("/api/client/projects", json=member["credentials"])
    assert response.status_code == 200, response.text
    return response.json()["id"]


def doc(text):
    return {"type": "doc", "content": [
        {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Scope"}]},
        {"type": "paragraph", "content": [{"type": "text", "text": text}]},
    ]}


def owner_revision(client, pid):
    return client.get(f"/api/collaboration/owner/{pid}/project").json()["brief_revision"]


def save_doc(client, pid, text, base_revision=None, extra=None):
    body = {"sections": {"rich_document": doc(text), "rich_document_text": text, **(extra or {})},
            "edited_fields": ["rich_document", "rich_document_text"]}
    if base_revision is not None:
        body["base_revision"] = base_revision
    response = client.patch(f"/api/projects/{pid}/brief", json=body)
    assert response.status_code == 200, response.text
    return response


def setup_shared(client, monkeypatch, name="Live brief", text="Initial agreed scope."):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = setup(client, name)
    save_doc(client, pid, text)
    shared = client.patch(f"/api/projects/{pid}/brief/sharing", json={"shared": True})
    assert shared.status_code == 200, shared.text
    assert shared.json()["brief_shared"] is True
    return pid


def test_sharing_is_persistent_and_minimal_permissions_do_not_block_sharing(client, monkeypatch):
    pid = setup(client, "Sharing flag")
    save_doc(client, pid, "Saved scope.")
    imported = TestClient(app)
    assert imported.get(f"/api/projects/{pid}").status_code == 401
    enabled = client.patch(f"/api/projects/{pid}/brief/sharing", json={"shared": True})
    assert enabled.status_code == 200 and enabled.json()["brief_shared"] is True
    with SessionLocal() as db:
        project = db.get(Project, pid)
        assert project.brief_shared is True
        rows = db.scalars(select(SharedBrief).where(SharedBrief.project_id == pid)).all()
        assert len(rows) == 1 and rows[0].number == 1
    # Re-enabling is idempotent and does not add revisions.
    again = client.patch(f"/api/projects/{pid}/brief/sharing", json={"shared": True})
    assert again.status_code == 200
    with SessionLocal() as db:
        assert len(db.scalars(select(SharedBrief).where(SharedBrief.project_id == pid)).all()) == 1
    disabled = client.patch(f"/api/projects/{pid}/brief/sharing", json={"shared": False})
    assert disabled.status_code == 200 and disabled.json()["brief_shared"] is False
    assert client.get(f"/api/projects/{pid}").json()["brief_shared"] is False


def test_shared_brief_shows_identical_saved_document_and_client_permissions(client, monkeypatch):
    pid = setup_shared(client, monkeypatch, "Parity")
    owner = f"/api/collaboration/owner/{pid}"
    alex = add_member(client, pid, "Alex", ["brief", "approve", "request_revision"])
    sarah = add_member(client, pid, "Sarah", ["brief", "approve", "request_revision"])
    alex_browser, sarah_browser = TestClient(app), TestClient(app)
    alex_api = f"/api/collaboration/client/{connect(alex_browser, alex)}"
    sarah_api = f"/api/collaboration/client/{connect(sarah_browser, sarah)}"
    owner_view = client.get(owner + "/project").json()
    shared = owner_view["shared_brief"]
    assert shared["current"] is True and shared["document"] == doc("Initial agreed scope.")
    expected_summary = [
        {"id": alex["member"]["id"], "name": "Alex", "status": "awaiting", "acted_at": None,
         "approval_id": None, "request_id": None, "request_body": ""},
        {"id": sarah["member"]["id"], "name": "Sarah", "status": "awaiting", "acted_at": None,
         "approval_id": None, "request_id": None, "request_body": ""},
    ]
    for browser, api in ((alex_browser, alex_api), (sarah_browser, sarah_api)):
        view = browser.get(api + "/project").json()
        assert view["brief_shared"] is True
        assert view["brief_revision"] == owner_view["brief_revision"]
        assert view["shared_brief"]["document"] == shared["document"]
        assert view["shared_brief"]["body"] == shared["body"] == "Scope\n\nInitial agreed scope."
        assert view["shared_brief"]["approval_summary"] == expected_summary
        assert view["shared_brief"]["my_status"] == "awaiting"
        assert view["shared_brief"]["can_approve"] is True
        assert view["shared_brief"]["required_count"] == 2 and view["shared_brief"]["approved_count"] == 0
        assert "pricing" not in view and "estimates" not in view and view["requirements"] == []
    # History is identical for clients and records immutable revisions.
    history = alex_browser.get(alex_api + "/brief/history").json()["items"]
    assert len(history) == 1 and history[0]["document"] == shared["document"] and history[0]["current"] is True
    assert history[0]["required"] == 2


def test_independent_approvals_and_correction_requests_do_not_overwrite(client, monkeypatch):
    pid = setup_shared(client, monkeypatch, "Independent records")
    owner = f"/api/collaboration/owner/{pid}"
    alex = add_member(client, pid, "Alex", ["brief", "approve", "request_revision"])
    sarah = add_member(client, pid, "Sarah", ["brief", "approve", "request_revision"])
    alex_browser, sarah_browser = TestClient(app), TestClient(app)
    alex_api = f"/api/collaboration/client/{connect(alex_browser, alex)}"
    sarah_api = f"/api/collaboration/client/{connect(sarah_browser, sarah)}"
    first = alex_browser.get(alex_api + "/project").json()["shared_brief"]
    assert first["number"] == 1
    alex_approval = alex_browser.post(alex_api + "/reviews", json={
        "kind": "approval", "body": "Approved by Alex.", "entity_id": first["id"], "revision": first["revision"]})
    assert alex_approval.status_code == 201, alex_approval.text
    assert alex_approval.json()["status"] == "accepted"
    correction = sarah_browser.post(sarah_api + "/reviews", json={
        "kind": "revision", "body": "Please add mobile screens.", "entity_id": first["id"],
        "revision": first["revision"]})
    assert correction.status_code == 201, correction.text
    assert correction.json()["status"] == "pending"
    # Alex's approval record remains intact while Sarah's request is pending.
    alex_view = alex_browser.get(alex_api + "/project").json()["shared_brief"]
    sarah_row = next(row for row in alex_view["approval_summary"] if row["name"] == "Sarah")
    alex_row = next(row for row in alex_view["approval_summary"] if row["name"] == "Alex")
    assert alex_row["status"] == "approved" and alex_row["approval_id"] == alex_approval.json()["id"]
    assert sarah_row["status"] == "changes_requested" and sarah_row["request_id"] == correction.json()["id"]
    assert sarah_row["request_body"] == ""  # Another client's request body is private.
    owner_view = client.get(owner + "/project").json()["shared_brief"]
    owner_sarah = next(row for row in owner_view["approval_summary"] if row["name"] == "Sarah")
    assert owner_sarah["request_body"] == "Please add mobile screens."
    assert owner_view["approved_count"] == 1 and not owner_view["fully_approved"]
    assert owner_view["changes_requested_count"] == 1
    assert [row["name"] for row in owner_view["approvals"]] == ["Alex"]
    # Sarah cannot approve while her correction is pending; a non-approver gets 403.
    sarah_approval = sarah_browser.post(sarah_api + "/reviews", json={
        "kind": "approval", "body": "Approved after all.", "entity_id": first["id"], "revision": first["revision"]})
    assert sarah_approval.status_code == 201  # A distinct record; current request still takes precedence.
    assert next(row for row in client.get(owner + "/project").json()["shared_brief"]["approval_summary"]
                if row["name"] == "Sarah")["status"] == "changes_requested"
    outsider = add_member(client, pid, "Lee", ["brief", "request_revision"])
    outsider_browser = TestClient(app)
    outsider_api = f"/api/collaboration/client/{connect(outsider_browser, outsider)}"
    assert outsider_browser.post(outsider_api + "/reviews", json={
        "kind": "approval", "body": "Not allowed.", "entity_id": first["id"],
        "revision": first["revision"]}).status_code == 403
    assert outsider_browser.post(outsider_api + "/reviews", json={
        "kind": "revision", "body": "Please clarify hosting.", "entity_id": first["id"],
        "revision": first["revision"]}).status_code == 201
    # Outsider does not count toward required approvers or unanimous approval.
    after_outsider = client.get(owner + "/project").json()["shared_brief"]
    assert after_outsider["required_count"] == 2
    assert {row["name"] for row in after_outsider["approval_summary"]} == {"Alex", "Sarah"}
    assert len(client.get(owner + "/reviews").json()["items"]) >= 3


def test_new_revision_resets_approvals_and_older_records_stay_in_history(client, monkeypatch):
    pid = setup_shared(client, monkeypatch, "Revision resets")
    owner = f"/api/collaboration/owner/{pid}"
    alex = add_member(client, pid, "Alex", ["brief", "approve", "request_revision"])
    sarah = add_member(client, pid, "Sarah", ["brief", "approve", "request_revision"])
    alex_browser, sarah_browser = TestClient(app), TestClient(app)
    alex_api = f"/api/collaboration/client/{connect(alex_browser, alex)}"
    sarah_api = f"/api/collaboration/client/{connect(sarah_browser, sarah)}"
    first = alex_browser.get(alex_api + "/project").json()["shared_brief"]
    for browser, api, body in ((alex_browser, alex_api, "Alex approved."), (sarah_browser, sarah_api, "Sarah approved.")):
        assert browser.post(api + "/reviews", json={"kind": "approval", "body": body,
            "entity_id": first["id"], "revision": first["revision"]}).status_code == 201
    assert client.get(owner + "/project").json()["shared_brief"]["fully_approved"] is True
    # Metadata-only changes do not create a new revision.
    revision = owner_revision(client, pid)
    client.patch(f"/api/projects/{pid}/brief", json={"sections": {"commercial_terms": "Net 15"},
        "edited_fields": ["commercial_terms"], "base_revision": revision})
    with SessionLocal() as db:
        assert len(db.scalars(select(SharedBrief).where(SharedBrief.project_id == pid)).all()) == 1
    # Stale base_revision is fenced with 409.
    stale = client.patch(f"/api/projects/{pid}/brief", json={
        "sections": {"overview": "Stale"}, "edited_fields": ["overview"], "base_revision": "not-current"})
    assert stale.status_code == 409
    # Authoritative content change creates revision 2 and requires fresh approvals.
    second_revision = owner_revision(client, pid)
    save_doc(client, pid, "Second agreed scope.", second_revision)
    second = alex_browser.get(alex_api + "/project").json()["shared_brief"]
    assert second["revision"] != first["revision"] and second["number"] == 2
    assert second["approvals"] == [] and second["my_status"] == "awaiting"
    assert second["approved_count"] == 0 and second["fully_approved"] is False
    # Reusing the previous revision or shared id is rejected.
    assert alex_browser.post(alex_api + "/reviews", json={"kind": "approval", "body": "Old approval.",
        "entity_id": first["id"], "revision": first["revision"]}).status_code == 409
    assert alex_browser.post(alex_api + "/reviews", json={"kind": "approval", "body": "Wrong record.",
        "entity_id": first["id"], "revision": second["revision"]}).status_code == 409
    # Historical revision keeps prior approval records and old content.
    history = alex_browser.get(alex_api + "/brief/history").json()["items"]
    assert [row["number"] for row in history] == [2, 1]
    old = next(row for row in history if row["number"] == 1)
    assert old["current"] is False and len(old["approvals"]) == 2
    assert old["approvals"][0]["name"] in {"Alex", "Sarah"}
    assert old["document"] == doc("Initial agreed scope.")
    assert next(row for row in history if row["number"] == 2)["approvals"] == []
    # Fresh approvals apply only to revision 2.
    for browser, api, body in ((alex_browser, alex_api, "Alex re-approved."), (sarah_browser, sarah_api, "Sarah re-approved.")):
        assert browser.post(api + "/reviews", json={"kind": "approval", "body": body,
            "entity_id": second["id"], "revision": second["revision"]}).status_code == 201
    assert client.get(owner + "/project").json()["shared_brief"]["fully_approved"] is True
    # Saving the old document again creates a fresh revision (old approvals never rebind).
    revision = owner_revision(client, pid)
    save_doc(client, pid, "Initial agreed scope.", revision)
    third = alex_browser.get(alex_api + "/project").json()["shared_brief"]
    assert third["number"] == 3 and third["revision"] not in {first["revision"], second["revision"]}
    assert third["approvals"] == [] and third["fully_approved"] is False


def test_accepting_rebuilt_brief_keeps_previous_revision_in_history(client, monkeypatch):
    pid = setup_shared(client, monkeypatch, "Accepted rebuild", "Previous saved brief.")
    owner = f"/api/collaboration/owner/{pid}"
    before = client.get(owner + "/brief/history").json()["items"]
    assert len(before) == 1
    old_revision = before[0]
    assert old_revision["document"] == doc("Previous saved brief.")

    with SessionLocal() as db:
        draft = workspace.working_brief(db, db.get(Project, pid))
        sections = draft.sections
        sections["suggested_document"] = {
            **sections,
            "rich_document": doc("Accepted rebuilt brief."),
            "rich_document_text": "Accepted rebuilt brief.",
        }
        draft.content = json.dumps(sections, ensure_ascii=False)
        db.commit()

    accepted = client.post(f"/api/projects/{pid}/brief/suggestion/accept")
    assert accepted.status_code == 200, accepted.text
    history = client.get(owner + "/brief/history").json()
    assert history["total"] == 2
    assert [row["number"] for row in history["items"]] == [2, 1]
    current, previous = history["items"]
    assert current["current"] is True
    assert current["document"] == doc("Accepted rebuilt brief.")
    assert previous["id"] == old_revision["id"]
    assert previous["current"] is False
    assert previous["document"] == doc("Previous saved brief.")


def test_disabling_sharing_revokes_client_access_and_permission_changes_apply(client, monkeypatch):
    pid = setup_shared(client, monkeypatch, "Sharing revoke", "Private draft.")
    owner = f"/api/collaboration/owner/{pid}"
    alex = add_member(client, pid, "Alex", ["brief", "approve", "request_revision"])
    browser = TestClient(app)
    api = f"/api/collaboration/client/{connect(browser, alex)}"
    first = browser.get(api + "/project").json()["shared_brief"]
    assert browser.post(api + "/reviews", json={"kind": "approval", "body": "Approved.",
        "entity_id": first["id"], "revision": first["revision"]}).status_code == 201
    # Revoking approval permission removes the member from the active approver set.
    updated = client.patch(f"/api/projects/{pid}/members/{alex['member']['id']}", json={
        "name": "Alex", "role": "", "permissions": ["brief", "request_revision"]})
    assert updated.status_code == 200, updated.text
    view = browser.get(api + "/project").json()["shared_brief"]
    assert view["required_count"] == 0 and view["my_status"] is None and view["can_approve"] is False
    assert view["approval_summary"] == [] and view["approvals"] == []
    assert browser.post(api + "/reviews", json={"kind": "approval", "body": "No longer allowed.",
        "entity_id": first["id"], "revision": first["revision"]}).status_code == 403
    # Removing the brief permission hides the brief and history entirely.
    client.patch(f"/api/projects/{pid}/members/{alex['member']['id']}", json={
        "name": "Alex", "role": "", "permissions": ["chat"]})
    hidden = browser.get(api + "/project").json()
    assert "shared_brief" not in hidden and "brief_revision" not in hidden
    assert browser.get(api + "/brief/history").status_code == 403
    # Restore access, then disable sharing: clients cannot read or approve the brief.
    client.patch(f"/api/projects/{pid}/members/{alex['member']['id']}", json={
        "name": "Alex", "role": "", "permissions": ["brief", "approve", "request_revision"]})
    disabled = client.patch(f"/api/projects/{pid}/brief/sharing", json={"shared": False})
    assert disabled.status_code == 200
    closed = browser.get(api + "/project").json()
    assert closed["brief_shared"] is False and closed["shared_brief"] is None and closed["brief_revision"] == ""
    assert browser.get(api + "/brief/history").status_code == 403
    assert browser.post(api + "/reviews", json={"kind": "approval", "body": "Blocked.",
        "entity_id": first["id"], "revision": first["revision"]}).status_code == 409
    # Edits while unshared stay private until sharing is enabled again.
    save_doc(client, pid, "Updated private draft.")
    with SessionLocal() as db:
        assert len(db.scalars(select(SharedBrief).where(SharedBrief.project_id == pid)).all()) == 1
    assert client.get(owner + "/brief/draft").json()["body"] == "Scope\n\nUpdated private draft."
    client.patch(f"/api/projects/{pid}/brief/sharing", json={"shared": True})
    reopened = browser.get(api + "/project").json()["shared_brief"]
    assert reopened["number"] == 2 and reopened["document"] == doc("Updated private draft.")
    assert reopened["approvals"] == [] and reopened["my_status"] == "awaiting"
    history = browser.get(api + "/brief/history").json()["items"]
    assert [row["number"] for row in history] == [2, 1]


def test_later_approver_and_removed_approver_are_reflected_dynamically(client, monkeypatch):
    pid = setup_shared(client, monkeypatch, "Dynamic approvers")
    owner = f"/api/collaboration/owner/{pid}"
    alex = add_member(client, pid, "Alex", ["brief", "approve"])
    browser = TestClient(app)
    api = f"/api/collaboration/client/{connect(browser, alex)}"
    first = browser.get(api + "/project").json()["shared_brief"]
    assert first["required_count"] == 1
    assert browser.post(api + "/reviews", json={"kind": "approval", "body": "Approved.",
        "entity_id": first["id"], "revision": first["revision"]}).status_code == 201
    assert client.get(owner + "/project").json()["shared_brief"]["fully_approved"] is True
    # A new approver joining later sees the current revision and must approve it.
    james = add_member(client, pid, "James", ["brief", "approve"])
    james_browser = TestClient(app)
    james_api = f"/api/collaboration/client/{connect(james_browser, james)}"
    james_view = james_browser.get(james_api + "/project").json()["shared_brief"]
    assert james_view["revision"] == first["revision"]
    assert james_view["required_count"] == 2 and james_view["approved_count"] == 1
    assert james_view["fully_approved"] is False and james_view["my_status"] == "awaiting"
    assert james_browser.post(james_api + "/reviews", json={"kind": "approval", "body": "James approved.",
        "entity_id": first["id"], "revision": first["revision"]}).status_code == 201
    assert client.get(owner + "/project").json()["shared_brief"]["fully_approved"] is True
    # Suspending an approver removes them from required count.
    client.post(f"/api/projects/{pid}/members/{james['member']['id']}/access", json={"action": "suspend"})
    after = client.get(owner + "/project").json()["shared_brief"]
    assert after["required_count"] == 1
    assert after["approval_summary"][0]["name"] == "Alex" and after["approval_summary"][0]["status"] == "approved"
    assert james_browser.get(james_api + "/project").status_code == 403


def test_shared_brief_privacy_excludes_estimates_private_questions_and_suggestions(client, monkeypatch):
    pid = setup_shared(client, monkeypatch, "Privacy", "Public scope only.")
    with SessionLocal() as db:
        project = db.get(Project, pid)
        db.add(PricingFeature(project_id=pid, name="Secret internal line", price_paise=98765400,
                              included=True, essential=True))
        db.add(Requirement(project_id=pid, field="feature", title="Confirmed feature",
                           value="Build catalogue", category="confirmed", quote="Build catalogue."))
        private = Question(project_id=pid, text="What is the secret launch risk?", field="general", shared=False)
        shared = Question(project_id=pid, text="Who provides product photos?", field="content_ownership", shared=True)
        db.add_all([private, shared])
        db.commit()
        draft = workspace.working_brief(db, db.get(Project, pid))
        facts = workspace.compose_brief(db, db.get(Project, pid))
        assert "estimate" in facts and "987,654" in json.dumps(facts["estimate"])
        public = workspace.generation_facts(db, db.get(Project, pid), facts)
        assert "estimate" not in public and "document_fact_hashes" not in public
        assert public["client_questions"] == ["Who provides product photos?"]
        # A legacy structured saved brief never exposes the internal estimate.
        legacy = dict(draft.sections)
        legacy.pop("rich_document", None)
        legacy.pop("rich_document_text", None)
        draft.content = json.dumps({**legacy, "overview": "Public summary", "estimate": facts["estimate"],
                                    "commercial_terms": "Net 30"}, ensure_ascii=False)
        draft.edited_fields = "[]"
        from app.services import live_brief as live
        live.sync_shared_revision(db, db.get(Project, pid), draft=draft)
        db.commit()
        row = live.latest_shared(db, pid)
        assert row is not None
        assert "987,654" not in row.content and "Secret internal line" not in row.content
        assert "Public summary" in row.content
    alex = add_member(client, pid, "Alex", ["brief", "approve"])
    browser = TestClient(app)
    api = f"/api/collaboration/client/{connect(browser, alex)}"
    view = browser.get(api + "/project").json()
    dumped = json.dumps(view)
    assert "Secret internal line" not in dumped and "987,654" not in dumped
    assert "secret launch risk" not in dumped
    assert "pricing" not in view and "estimates" not in view
    assert all("Confirmed feature" not in json.dumps(row) for row in view["requirements"])
    shared_brief = view["shared_brief"]
    assert "987,654" not in json.dumps(shared_brief)


def test_legacy_publish_endpoint_fences_revision_and_uses_dynamic_approvers(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = setup(client, "Legacy publish")
    owner = f"/api/collaboration/owner/{pid}"
    alex = add_member(client, pid, "Alex", ["brief", "approve"])
    save_doc(client, pid, "Legacy shared scope.")
    revision = owner_revision(client, pid)
    bad = client.post(owner + "/brief/publish", json={"revision": "0" * 64})
    assert bad.status_code == 409
    published = client.post(owner + "/brief/publish", json={"revision": revision,
        "approvers": [alex["member"]["id"]]})
    assert published.status_code == 200, published.text
    browser = TestClient(app)
    api = f"/api/collaboration/client/{connect(browser, alex)}"
    view = browser.get(api + "/project").json()["shared_brief"]
    assert view["document"] == doc("Legacy shared scope.") and view["required_count"] == 1
    assert browser.post(api + "/reviews", json={"kind": "approval", "body": "Approved.",
        "entity_id": view["id"], "revision": view["revision"]}).status_code == 201
    assert browser.get(api + "/project").json()["shared_brief"]["fully_approved"] is True
    # A client cannot call the owner publication endpoint.
    assert browser.post(owner + "/brief/publish", json={"revision": revision}).status_code in {401, 403}


def test_owner_chooses_shared_revisions_and_deletes_history(client, monkeypatch):
    pid = setup_shared(client, monkeypatch, "Revision controls", "First scope.")
    owner = f"/api/collaboration/owner/{pid}"
    alex = add_member(client, pid, "Alex", ["brief", "approve", "request_revision"])
    browser = TestClient(app)
    api = f"/api/collaboration/client/{connect(browser, alex)}"
    save_doc(client, pid, "Second scope.", owner_revision(client, pid))
    save_doc(client, pid, "Third scope.", owner_revision(client, pid))
    history = client.get(owner + "/brief/history").json()["items"]
    assert [row["number"] for row in history] == [3, 2, 1]
    rev1, rev2, rev3 = (next(row for row in history if row["number"] == number) for number in (1, 2, 3))
    assert all(row["shared"] is True for row in history) and history[0]["current"] is True

    # Clients always see the latest revision the owner has chosen to share.
    assert browser.get(api + "/project").json()["shared_brief"]["number"] == 3
    assert client.patch(f"{owner}/brief/history/{rev3['id']}", json={"shared": False}).status_code == 200
    client_view = browser.get(api + "/project").json()
    assert client_view["shared_brief"]["id"] == rev2["id"]
    assert client_view["shared_brief"]["number"] == 2 and client_view["shared_brief"]["current"] is True
    assert [row["number"] for row in browser.get(api + "/brief/history").json()["items"]] == [2, 1]
    owner_history = client.get(owner + "/brief/history").json()["items"]
    hidden = next(row for row in owner_history if row["id"] == rev3["id"])
    assert hidden["shared"] is False and hidden["current"] is False
    assert next(row for row in owner_history if row["id"] == rev2["id"])["current"] is True
    # Approvals are accepted only for a currently shared revision.
    approval = browser.post(api + "/reviews", json={
        "kind": "approval", "body": "Approved second scope.", "entity_id": rev2["id"],
        "revision": rev2["revision"]})
    assert approval.status_code == 201, approval.text
    assert browser.post(api + "/reviews", json={
        "kind": "approval", "body": "Cannot approve hidden.", "entity_id": rev3["id"],
        "revision": rev3["revision"]}).status_code == 409

    # The owner can re-share a revision, unshare it again, and delete it.
    assert client.patch(f"{owner}/brief/history/{rev3['id']}", json={"shared": True}).status_code == 200
    assert browser.get(api + "/project").json()["shared_brief"]["id"] == rev3["id"]
    assert not browser.get(api + "/project").json()["shared_brief"]["approvals"]
    assert client.patch(f"{owner}/brief/history/{rev3['id']}", json={"shared": False}).status_code == 200
    deleted = client.delete(f"{owner}/brief/history/{rev3['id']}")
    assert deleted.status_code == 200 and deleted.json()["deleted"] is True
    assert [row["number"] for row in client.get(owner + "/brief/history").json()["items"]] == [2, 1]
    fallback = browser.get(api + "/project").json()["shared_brief"]
    assert fallback["id"] == rev2["id"] and fallback["approved_count"] == 1 and fallback["fully_approved"] is True
    assert client.patch(f"{owner}/brief/history/{rev3['id']}", json={"shared": True}).status_code == 404
    assert browser.post(api + "/reviews", json={
        "kind": "approval", "body": "Deleted revision.", "entity_id": rev3["id"],
        "revision": rev3["revision"]}).status_code == 409
    # Clients can never administer revision visibility or deletion.
    assert browser.patch(api + f"/brief/history/{rev2['id']}", json={"shared": False}).status_code == 403
    assert browser.delete(api + f"/brief/history/{rev2['id']}").status_code == 403

    # Hiding the remaining shared revisions removes client access until a new one is saved.
    assert client.patch(f"{owner}/brief/history/{rev2['id']}", json={"shared": False}).status_code == 200
    assert browser.get(api + "/project").json()["shared_brief"]["id"] == rev1["id"]
    assert client.delete(f"{owner}/brief/history/{rev1['id']}").status_code == 200
    empty = browser.get(api + "/project").json()
    assert empty["shared_brief"] is None and empty["brief_revision"] == ""
    assert browser.get(api + "/brief/history").json()["items"] == []
    # Reading after deletion must not resurrect a deleted revision.
    assert browser.get(api + "/project").json()["shared_brief"] is None
    assert [row["id"] for row in client.get(owner + "/brief/history").json()["items"]] == [rev2["id"]]
    assert browser.get(api + "/brief/history").json()["items"] == []

    # A later saved content revision appears fresh with no old approvals.
    save_doc(client, pid, "Fourth scope.", owner_revision(client, pid))
    fresh = browser.get(api + "/project").json()["shared_brief"]
    assert fresh["number"] == 4 and fresh["document"] == doc("Fourth scope.")
    assert fresh["approvals"] == [] and fresh["fully_approved"] is False
