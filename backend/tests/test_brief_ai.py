import json

from app.db import SessionLocal
from app.models import BriefVersion, ClientResponse, Project, Question, RequestSnapshot, Requirement
from app.services import ai


def test_brief_helper_answers_with_cited_project_evidence(client, monkeypatch):
    project_id = client.post("/api/projects", json={"name": "Brief helper"}).json()["id"]
    with SessionLocal() as db:
        project = db.get(Project, project_id)
        request = RequestSnapshot(project_id=project_id, seq=1, text="Build a bakery site.")
        reply = ClientResponse(project_id=project_id, seq=1, text="I want a simple catalogue admin page.")
        requirement = Requirement(project_id=project_id, title="Catalogue management", field="feature",
                                  category="confirmed", value="Client can manage products.",
                                  quote="I want a simple catalogue admin page.")
        db.add_all([request, reply, requirement])
        db.flush()
        db.add(Question(project_id=project_id, text="Should the site take payments?", status="open",
                        shared=True, field="payments"))
        db.add(BriefVersion(project_id=project_id, version_no=1, status="draft",
                            content=json.dumps({"title": "Bakery site", "scope": "Catalogue admin page"})))
        db.commit()

    calls = []

    def provider(system, encoded, name, schema, **kwargs):
        data = json.loads(encoded)
        calls.append((system, data, name, schema))
        assert data["current_brief"]["scope"] == "Catalogue admin page"
        assert "I want a simple catalogue admin page." in data["evidence"]["REPLY-01"]["content"]
        assert "Should the site take payments?" in data["evidence"]["QUESTION-01"]["content"]
        assert "client_name" not in data["project_context"]
        assert schema["properties"]["evidence_refs"]["items"]["enum"]
        return {
            "assessment": "supported",
            "answer": "The project records support a catalogue admin page.",
            "evidence_refs": ["REQ-01", "REPLY-01"],
        }

    monkeypatch.setattr(ai, "_call_provider", provider)
    response = client.post(f"/api/projects/{project_id}/brief/ask", json={
        "question": "Is the catalogue admin page confirmed?",
        "history": [{"role": "user", "content": "Please check the scope."}],
    })

    assert response.status_code == 200
    data = response.json()
    assert data["assessment"] == "supported"
    assert data["answer"] == "The project records support a catalogue admin page."
    assert [row["reference"] for row in data["evidence"]] == ["REQ-01", "REPLY-01"]
    assert calls[0][2] == "brief_accuracy_helper"


def test_brief_helper_rejects_unverified_ai_citations(client, monkeypatch):
    project_id = client.post("/api/projects", json={"name": "Brief helper citations"}).json()["id"]
    monkeypatch.setattr(ai, "_call_provider", lambda *args, **kwargs: {
        "assessment": "supported",
        "answer": "This is supported.",
        "evidence_refs": ["MADE-UP-99"],
    })

    response = client.post(f"/api/projects/{project_id}/brief/ask", json={
        "question": "Is this detail correct?",
    })

    assert response.status_code == 503
    assert response.json()["detail"] == "The AI helper is unavailable. Try again shortly."


def test_brief_helper_requires_nonblank_question(client):
    project_id = client.post("/api/projects", json={"name": "Brief helper input"}).json()["id"]

    response = client.post(f"/api/projects/{project_id}/brief/ask", json={"question": "  "})

    assert response.status_code == 422
