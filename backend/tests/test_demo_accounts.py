from datetime import timedelta

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.account_models import FreelancerAccount
from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import utcnow
from app.services import demo


def test_demo_uses_separate_editable_copies_and_preserves_role_permissions(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    lead = TestClient(app)
    stranger = TestClient(app)

    assert lead.post("/api/account/freelancer/demo").status_code == 200
    project_id = lead.get("/api/projects").json()["projects"][0]["id"]
    project = lead.get(f"/api/projects/{project_id}").json()
    assert project["budget_paise"] == 1_000_000
    assert project["totals"]["total_paise"] == 2_200_000
    assert project["plan"]["progress"]["percent"] == 15
    assert not project["plan"]["stale"]
    assert "Vercel" in project["brief"]["sections"]["rich_document_text"]
    assert any(r["category"] == "excluded" and "payment" in r["title"].lower() for r in project["requirements"])
    assert lead.post("/api/account/client/demo").status_code == 409

    assert stranger.post("/api/account/freelancer/demo").status_code == 200
    assert stranger.get(f"/api/projects/{project_id}").status_code == 404

    assert lead.delete("/api/account/session").status_code == 204
    assert lead.post("/api/account/client/login", json={
        "email": demo.EMAILS["client"], "password": demo.PASSWORD,
    }).status_code == 200
    connection = lead.get("/api/client/projects").json()["projects"][0]["id"]
    shared = lead.get(f"/api/collaboration/client/{connection}/project").json()
    assert shared["shared_brief"]["my_status"] == "approved"
    assert shared["shared_brief"]["current"]
    assert shared["progress"] == 15
    assert any(q["status"] == "open" and q["field"] == "search_behavior" for q in shared["questions"])
    assert lead.get("/api/projects").status_code == 403

    assert lead.delete("/api/account/session").status_code == 204
    assert lead.post("/api/account/freelancer/demo").status_code == 200
    assert lead.get(f"/api/projects/{project_id}").status_code == 200


def test_demo_entry_is_reserved_and_demo_sessions_expire(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    browser = TestClient(app)
    signup = {"name": "Imposter", "email": demo.EMAILS["client"],
              "password": demo.PASSWORD, "confirm_password": demo.PASSWORD}
    assert browser.post("/api/account/client/signup", json=signup).status_code == 422
    assert browser.post("/api/account/freelancer/login", json={
        "email": demo.EMAILS["freelancer"], "password": "incorrect-demo-password",
    }).status_code == 401
    account = browser.post("/api/account/client/demo").json()["account"]
    with SessionLocal() as db:
        row = db.get(FreelancerAccount, account["id"])
        row.demo_expires_at = utcnow() - timedelta(seconds=1)
        db.commit()

    assert browser.get("/api/client/projects").status_code == 401
    replacement = browser.post("/api/account/client/demo")
    assert replacement.status_code == 200
    assert replacement.json()["account"]["id"] != account["id"]
    with SessionLocal() as db:
        assert db.get(FreelancerAccount, account["id"]) is None
