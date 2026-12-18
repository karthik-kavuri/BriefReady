"""Regression tests for the Extract -> Validate -> Review Flagged -> Apply workflow."""
import json
import httpx

from app.config import settings
from app.services import ai


def _mock_adaption(monkeypatch, handler):
    monkeypatch.setattr(settings, "ai_provider", "adaption")
    monkeypatch.setattr(settings, "adaption_api_key", "test-secret")
    monkeypatch.setattr(settings, "adaption_model", "glm-5.3-flash")
    monkeypatch.setattr(settings, "adaption_fallback_model", "")
    monkeypatch.setattr(settings, "ai_enabled", True)
    original_client = httpx.Client
    calls = []

    def transport(request):
        payload = json.loads(request.content)
        schema_name = payload["response_format"]["json_schema"]["name"]
        calls.append(schema_name)
        if schema_name == "request_intake":
            content = {
                "classification": "valid",
                "reason": "This is a project request.",
                "suggestion": "",
            }
        else:
            content = handler(payload)
        return httpx.Response(200, json={
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(content)}}],
        })

    monkeypatch.setattr(ai.httpx, "Client", lambda **kw: original_client(
        transport=httpx.MockTransport(transport), **kw,
    ))
    return calls


def test_conference_separates_event_date_from_delivery_deadline(client, monkeypatch):
    calls = _mock_adaption(monkeypatch, lambda _p: {
        "requirements": [
            {"title": "Conference website", "field": "feature", "category": "confirmed",
             "value": "", "quote": "Build a website for our tech conference", "explanation": "Conference website.",
             "intent": "include", "phase": "", "condition": ""},
            {"title": "Event date", "field": "deadline", "category": "confirmed",
             "value": "Feb 20", "quote": "tech conference on Feb 20", "explanation": "Event date.",
             "intent": "include", "phase": "", "condition": ""},
            {"title": "Delivery deadline", "field": "deadline", "category": "confirmed",
             "value": "Feb 5", "quote": "delivered by Feb 5", "explanation": "Delivery deadline.",
             "intent": "include", "phase": "", "condition": ""},
        ],
        "question_updates": [],
    })
    r = client.post("/api/projects", json={
        "request_text": "Build a website for our tech conference on Feb 20. We need it delivered by Feb 5.",
    })
    assert r.status_code == 201
    p = r.json()
    active = [req for req in p["requirements"] if req["status"] == "active"]
    deadlines = [req["value"] for req in active if req["field"] == "deadline"]
    events = [req["value"] for req in active if req["field"] == "scope_detail" and "Feb 20" in req["value"]]
    assert deadlines == ["Feb 5"]
    assert events
    # Clean extraction skips the flagged second review, but the clarification
    # feature still reviews its candidate questions with its own prompt.
    assert calls[:3] == ["request_intake", "requirements", "question_reviews"]
    assert [call for call in calls[3:] if call != "project_plan"] == ["project_brief_document", "project_brief_document"]


def test_furniture_english_only_closes_translation_and_strips_bilingual(client, monkeypatch):
    def handle(payload):
        user_msg = payload["messages"][1]["content"]
        if "English only at launch" not in user_msg:
            return {
                "requirements": [
                    {"title": "Bilingual product catalogue", "field": "feature", "category": "confirmed",
                     "value": "", "quote": "Build a bilingual product catalogue", "explanation": "Catalogue.",
                     "intent": "include", "phase": "", "condition": ""},
                ],
                "question_updates": [],
            }
        return {
            "requirements": [
                {"title": "English-only launch", "field": "scope_detail", "category": "confirmed",
                 "value": "English only at launch", "quote": "English only at launch", "explanation": "English only.",
                 "intent": "include", "phase": "launch", "condition": ""},
                {"title": "Tamil language support", "field": "feature", "category": "unclear",
                 "value": "phase two", "quote": "Tamil in phase two", "explanation": "Deferred to phase two.",
                 "intent": "defer", "phase": "phase two", "condition": ""},
            ],
            "question_updates": [],
        }

    _mock_adaption(monkeypatch, handle)
    proj = client.post("/api/projects", json={"request_text": "Build a bilingual product catalogue."}).json()
    q_trans = client.post(f"/api/projects/{proj['id']}/questions", json={
        "text": "Which languages should we translate the catalogue into at launch?", "field": "other", "priority": 4,
    }).json()

    rep = client.post(f"/api/projects/{proj['id']}/responses", json={
        "text": "English only at launch; Tamil in phase two.",
    })
    assert rep.status_code == 201
    updated = rep.json()["project"]
    closed = next(q for q in updated["questions"] if q["id"] == q_trans["id"])
    assert closed["status"] == "answered"
    assert not any("bilingual" in pf["name"].lower() for pf in updated["pricing"])
    assert not any("tamil" in pf["name"].lower() for pf in updated["pricing"])
    assert not any("bilingual" in r["title"].lower() for r in updated["requirements"] if r["status"] == "active" and r["category"] == "confirmed")


def test_clinic_and_cafe_do_not_reask_answered_and_new_admin_stays_pending(client, monkeypatch):
    def handle(payload):
        user_msg = payload["messages"][1]["content"]
        if "dental clinic" in user_msg:
            return {
                "requirements": [
                    {"title": "Clinic website", "field": "feature", "category": "confirmed",
                     "value": "", "quote": "Build a dental clinic website", "explanation": "Clinic site.",
                     "intent": "include", "phase": "", "condition": ""},
                    {"title": "Hosting", "field": "hosting", "category": "confirmed",
                     "value": "Vercel", "quote": "hosted on Vercel", "explanation": "Client hosts on Vercel.",
                     "intent": "include", "phase": "", "condition": ""},
                    {"title": "Content ownership", "field": "content_ownership", "category": "confirmed",
                     "value": "Client provides photos and bios", "quote": "We provide all photos and bios",
                     "explanation": "Client provides content.", "intent": "include", "phase": "", "condition": ""},
                ],
                "question_updates": [],
            }
        if "add an admin dashboard" in user_msg:
            return {
                "requirements": [
                    {"title": "Admin dashboard", "field": "feature", "category": "confirmed",
                     "value": "", "quote": "Also add an admin dashboard.", "explanation": "New admin request.",
                     "intent": "include", "phase": "", "condition": ""},
                ],
                "question_updates": [],
            }
        return {
            "requirements": [
                {"title": "Cafe website", "field": "feature", "category": "confirmed",
                 "value": "", "quote": "Build a cafe website", "explanation": "Cafe site.",
                 "intent": "include", "phase": "", "condition": ""},
            ],
            "question_updates": [],
        }

    _mock_adaption(monkeypatch, handle)
    clinic = client.post("/api/projects", json={
        "request_text": "Build a dental clinic website hosted on Vercel. We provide all photos and bios.",
    }).json()
    open_fields = {q["field"] for q in clinic["questions"] if q["status"] == "open"}
    assert "hosting" not in open_fields
    assert "content_ownership" not in open_fields

    cafe = client.post("/api/projects", json={"request_text": "Build a cafe website."}).json()
    base_total = cafe["totals"]["total_paise"]
    rep = client.post(f"/api/projects/{cafe['id']}/responses", json={"text": "Also add an admin dashboard."})
    assert rep.status_code == 201
    cafe_after = rep.json()["project"]
    assert any(sc["feature_name"] == "Admin dashboard" and sc["decision"] == "pending" and not sc["applied"]
               for sc in cafe_after["scope_changes"])
    assert cafe_after["totals"]["total_paise"] == base_total
    assert not any(pf["name"] == "Admin dashboard" for pf in cafe_after["pricing"])


def test_two_websites_neither_site_needs_payments_no_third_website(client, monkeypatch):
    _mock_adaption(monkeypatch, lambda _p: {
        "requirements": [
            {"title": "Bakery website", "field": "feature", "category": "confirmed",
             "value": "", "quote": "Build a bakery website", "explanation": "Bakery site.",
             "intent": "include", "phase": "", "condition": ""},
            {"title": "Gym website", "field": "feature", "category": "confirmed",
             "value": "", "quote": "and a gym website", "explanation": "Gym site.",
             "intent": "include", "phase": "", "condition": ""},
            {"title": "Neither website", "field": "feature", "category": "confirmed",
             "value": "", "quote": "Neither site needs payments.", "explanation": "Third site.",
             "intent": "include", "phase": "", "condition": ""},
            {"title": "Online payments", "field": "feature", "category": "excluded",
             "value": "none", "quote": "Neither site needs payments.", "explanation": "No payments.",
             "intent": "exclude", "phase": "", "condition": ""},
        ],
        "question_updates": [],
    })
    r = client.post("/api/projects", json={
        "request_text": "Build a bakery website and a gym website. Neither site needs payments.",
    })
    assert r.status_code == 201
    p = r.json()
    assert {pf["name"] for pf in p["pricing"]} == {"Bakery website", "Gym website"}
    assert not any("neither" in d["text"].lower() for d in p["deliverables"])
    assert any(req["title"] == "Online payments" and req["category"] == "excluded" for req in p["requirements"])


def test_cod_and_school_uploads_close_questions_without_removing_application_form(client, monkeypatch):
    def handle(payload):
        user_msg = payload["messages"][1]["content"]
        if "No document uploads" in user_msg:
            return {
                "requirements": [
                    {"title": "Document upload", "field": "feature", "category": "excluded",
                     "value": "", "quote": "No document uploads.", "explanation": "Excluded.",
                     "intent": "exclude", "phase": "", "condition": ""},
                ],
                "question_updates": [],
            }
        if "school admissions" in user_msg:
            return {
                "requirements": [
                    {"title": "School admissions website", "field": "feature", "category": "confirmed",
                     "value": "", "quote": "Build a school admissions website", "explanation": "School site.",
                     "intent": "include", "phase": "", "condition": ""},
                    {"title": "Application submission", "field": "feature", "category": "confirmed",
                     "value": "", "quote": "Parents submit applications", "explanation": "App form.",
                     "intent": "include", "phase": "", "condition": ""},
                    {"title": "Document upload", "field": "feature", "category": "unclear",
                     "value": "", "quote": "maybe upload documents", "explanation": "Unclear uploads.",
                     "intent": "unclear", "phase": "", "condition": ""},
                ],
                "question_updates": [],
            }
        return {
            "requirements": [
                {"title": "Cash on delivery", "field": "order_payment_method", "category": "confirmed",
                 "value": "Cash on delivery", "quote": "Customers pay with cash on delivery.",
                 "explanation": "COD.", "intent": "include", "phase": "", "condition": ""},
            ],
            "question_updates": [],
        }

    _mock_adaption(monkeypatch, handle)
    school = client.post("/api/projects", json={
        "request_text": "Build a school admissions website. Parents submit applications. Maybe they should upload documents.",
    }).json()
    rep = client.post(f"/api/projects/{school['id']}/responses", json={"text": "No document uploads."}).json()["project"]
    assert not any("document upload" in q["text"].lower() and q["status"] == "open" for q in rep["questions"])
    assert any("application" in pf["name"].lower() for pf in rep["pricing"])

    store = client.post("/api/projects", json={"request_text": "Build a bakery website."}).json()
    q_cod = client.post(f"/api/projects/{store['id']}/questions", json={
        "text": "How should customers pay for their orders?", "field": "order_payment_method", "priority": 5,
    }).json()
    rep2 = client.post(f"/api/projects/{store['id']}/responses", json={
        "text": "Customers pay with cash on delivery.",
    }).json()["project"]
    closed_cod = next(q for q in rep2["questions"] if q["id"] == q_cod["id"])
    assert closed_cod["status"] == "answered"
