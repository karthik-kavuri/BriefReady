"""Client-facing exports require an explicit verdict for the exact text."""
import pytest

from app.services import ai


@pytest.mark.parametrize("kind", ["brief", "checklist", "questions"])
def test_share_review_releases_exact_approved_text(client, monkeypatch, kind):
    source = "Build a product catalogue. No online payments."
    project = client.post("/api/projects", json={"request_text": source}).json()
    outgoing = "Product catalogue\n\nNot included: online payments."

    def review(actual_kind, actual_text, record):
        assert actual_kind == kind
        assert actual_text == outgoing
        assert record["client_request"] == source
        return {"approved": True, "feedback": "", "text": "Unrequested rewrite"}

    monkeypatch.setattr(ai, "review_for_sharing", review)
    response = client.post(f"/api/projects/{project['id']}/brief/share-review",
                           json={"kind": kind, "text": outgoing})
    assert response.status_code == 200
    assert response.json() == {"text": outgoing}


@pytest.mark.parametrize("verdict,status", [
    ({"approved": False, "feedback": "Check the delivery date."}, 422),
    ({"approved": "true"}, 503),
    (None, 503),
])
def test_share_review_blocks_unapproved_content(client, monkeypatch, verdict, status):
    project = client.post("/api/projects", json={"request_text": "Build a site."}).json()

    def review(*_):
        if verdict is None:
            raise ai.AIUnavailable("provider failed")
        return verdict

    monkeypatch.setattr(ai, "review_for_sharing", review)
    response = client.post(f"/api/projects/{project['id']}/brief/share-review",
                           json={"kind": "brief", "text": "Delivery tomorrow."})
    assert response.status_code == status
    assert "text" not in response.json()
