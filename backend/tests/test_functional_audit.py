"""Regressions for issues discovered in the three-browser functional audit."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.services import ai
from conftest import ensure_account


def test_concurrent_suggestion_requests_share_one_cache_record(client, monkeypatch):
    pid = client.post("/api/projects", json={"name": "Concurrent suggestions"}).json()["id"]
    question = client.post(f"/api/projects/{pid}/questions", json={"text": "Who supplies the copy?"}).json()
    barrier = Barrier(2)

    def provider(*args, **kwargs):
        if args[2] == "answer_suggestions":
            barrier.wait(timeout=5)
        return {"items": [{"question_id": "Q1", "why": "Ownership determines the delivery responsibilities.",
            "choices": [{"text": "Our team supplies the copy.", "tradeoff": "Prepare it before content entry."},
                        {"text": "Please propose copywriting separately.", "tradeoff": "Requires scope review."}]}]}

    monkeypatch.setattr(ai, "_call_provider", provider)
    url = f"/api/collaboration/owner/{pid}/suggestions?question_id={question['id']}"

    def request(_):
        browser = TestClient(app)
        browser.cookies.update(client.cookies)
        return browser.get(url)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(request, range(2)))
    assert [row.status_code for row in responses] == [200, 200]
    assert responses[0].json() == responses[1].json()


def test_client_answer_applies_without_freelancer_approval_or_ai_queue(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = client.post("/api/projects", json={"name": "Background acceptance"}).json()["id"]
    owner = f"/api/collaboration/owner/{pid}"
    client.post(owner + "/group", json={"name": "Team"})
    member = client.post(f"/api/projects/{pid}/members", json={"name": "Writer",
        "password": "background-password", "permissions": ["requirements", "answer"]}).json()
    browser = TestClient(app)
    ensure_account(browser, "client")
    connection = browser.post("/api/client/projects", json=member["credentials"]).json()["id"]
    question = client.post(f"/api/projects/{pid}/questions", json={"text": "Who supplies descriptions?"}).json()
    assert client.post(f"/api/projects/{pid}/questions/share", json={
        "question_ids": [question["id"]], "shared": True}).status_code == 200
    def fail_if_called(*args, **kwargs):
        raise AssertionError("A client answer to a specific question should not require AI interpretation.")

    from app.services import client_decisions
    monkeypatch.setattr(client_decisions, "interpret", fail_if_called)
    response = browser.post(f"/api/collaboration/client/{connection}/reviews", json={
        "kind": "answer", "entity_id": question["id"], "body": "I supply the descriptions."})
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "accepted"
    current = client.get(f"/api/projects/{pid}").json()
    saved_question = next(row for row in current["questions"] if row["id"] == question["id"])
    assert saved_question["status"] == "answered"
    assert saved_question["answer"] == "I supply the descriptions."
    assert saved_question["answer_author"] == "Writer"


def test_reconciliation_preserves_a_new_request_against_an_old_exclusion(client, monkeypatch):
    from app.db import SessionLocal
    from app.models import Requirement
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    pid = client.post("/api/projects", json={"name": "Reconsidered scope"}).json()["id"]
    owner = f"/api/collaboration/owner/{pid}"
    client.post(owner + "/group", json={"name": "Team"})
    with SessionLocal() as db:
        db.add(Requirement(project_id=pid, field="feature", title="Email receipt",
            category="excluded", quote="Leave email receipts out of the first phase."))
        db.commit()
    assigned = client.post(f"/api/projects/{pid}/members", json={"name": "Client",
        "password": "receipt-password", "permissions": ["requirements", "scope"]}).json()
    browser = TestClient(app)
    ensure_account(browser, "client")
    connection = browser.post("/api/client/projects", json=assigned["credentials"]).json()["id"]
    text = "Please include emailed receipts when a customer places an order."
    review = browser.post(f"/api/collaboration/client/{connection}/reviews", json={
        "kind": "scope", "body": text}).json()

    def provider(_prompt, payload, name, _schema, **kwargs):
        if name == "discussion_review":
            return {"findings": [{"source_id": "S1", "quote": text,
                "title": "Receipt preference changed", "kind": "modify", "description": "New requested scope."}]}
        assert name in {"scope_reconciliation", "scope_reference_review"}
        return {"decisions": [{"finding_id": "F1", "feature_name": "Confirmation email",
                                "change_type": "add", "requirement_id": "R1",
                                **({"reference_matches_item": True, "source_quote": text} if name == "scope_reference_review" else {})}]}

    monkeypatch.setattr(ai, "_call_provider", provider)
    result = client.post(owner + "/analyze", json={"reviews": [review["id"]]})
    assert result.status_code == 200, result.text
    assert len(result.json()["scope_proposals"]) == 1
    project = client.get(f"/api/projects/{pid}").json()
    proposal = next(row for row in project["scope_changes"] if row["id"] == result.json()["scope_proposals"][0])
    assert proposal["feature_name"] == "Email receipt" and proposal["change_type"] == "add"
    assert proposal["decision"] == "pending"
