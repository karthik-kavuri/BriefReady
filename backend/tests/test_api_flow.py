"""End-to-end API workflow, following the official Round 2 test scenario."""
from __future__ import annotations

REQUEST = (
    "Build a modern e-commerce website with online payments, a simple admin dashboard "
    "and mobile support. I need it quickly."
)


def workspace(client, pid):
    r = client.get(f"/api/projects/{pid}")
    assert r.status_code == 200
    return r.json()


def test_full_workflow(client):
    # --- create + analyse ------------------------------------------------
    r = client.post("/api/projects", json={"request_text": REQUEST})
    assert r.status_code == 201
    data = r.json()
    pid = data["id"]
    assert not data["name"].rstrip().endswith((",", ";", ":", "-")), data["name"]

    by_cat = {}
    for req in data["requirements"]:
        by_cat.setdefault(req["category"], []).append(req)

    confirmed_titles = {x["title"] for x in by_cat.get("confirmed", [])}
    assert {"E-commerce store", "Online payments", "Admin dashboard", "Mobile support"} <= confirmed_titles

    # every confirmed/unclear item carries a quote that exists in the source
    for req in data["requirements"]:
        if req["category"] in {"confirmed", "unclear"}:
            assert req["quote"], req
            assert REQUEST[req["quote_start"]:req["quote_end"]] == req["quote"]

    unclear_fields = {x["field"] for x in by_cat.get("unclear", [])}
    assert "deadline" in unclear_fields

    missing_fields = {x["field"] for x in by_cat.get("missing", [])}
    assert {"budget", "payment_gateway", "page_count", "hosting",
            "content_ownership", "acceptance_criteria"} <= missing_fields
    # "quickly" is already a quoted deadline gap, so it is not repeated as missing.
    assert "deadline" not in missing_fields
    assert {"deadline", "design_direction"} <= unclear_fields

    assert data["brief"]["sections"]["budget"] == "To be confirmed"
    assert data["analysis_model"] == "rules-engine"
    assert data["questions"], "clarification questions must be generated"
    assert all(1 <= q["priority"] <= 5 for q in data["questions"])

    # --- response 1 ------------------------------------------------------
    r = client.post(f"/api/projects/{pid}/responses", json={
        "text": "The budget is INR 40,000. Use Razorpay for payments. "
                "I need the website within 30 days from approval. "
                "I will provide product photos and hosting."})
    assert r.status_code == 201
    out = r.json()
    answered = {a["code"] for a in out["answered"]}
    assert len(answered) >= 3
    ws = out["project"]
    assert ws["budget_paise"] == 4_000_000
    assert ws["brief"]["sections"]["budget"] == "INR 40,000"
    assert ws["brief"]["sections"]["deadline"] == "within 30 days from approval"
    assert ws["brief"]["sections"]["content_ownership"] == "Client"
    assert ws["brief"]["sections"]["responsibilities"][0]["value"] == "Client"
    answered_titles = {x["title"] for x in ws["requirements"] if x["category"] == "confirmed"}
    assert {"Client budget", "Delivery deadline", "Content ownership"} <= answered_titles
    assert ws["brief"]["sections"]["outstanding_decisions"]  # page count still open
    for a in out["answered"]:
        q = next(x for x in ws["questions"] if x["id"] == a["question_id"])
        assert q["answer_response_id"] == out["response_id"]

    # --- response 2: scope changes --------------------------------------
    r = client.post(f"/api/projects/{pid}/responses", json={
        "text": "Add Google login and live order tracking. Remove the admin dashboard. "
                "Use a minimal white design."})
    assert r.status_code == 201
    changes = r.json()["project"]["scope_changes"]
    adds = {c["feature_name"] for c in changes if c["change_type"] == "add"}
    removes = {c["feature_name"] for c in changes if c["change_type"] == "remove"}
    assert {"Google login", "Live order tracking"} <= adds
    assert "Admin dashboard" in removes

    ws = r.json()["project"]
    # Nothing is applied until the user decides.
    titles = {x["title"] for x in ws["requirements"] if x["category"] == "confirmed"}
    assert "Google login" not in titles
    assert all(c["decision"] == "pending" for c in ws["scope_changes"])
    admin_q = next(q for q in ws["questions"] if q["field"] == "admin_scope")
    assert admin_q["status"] == "open", "a removal request must not answer the admin scope question"

    # accept the login addition
    login = next(c for c in ws["scope_changes"] if c["feature_name"] == "Google login")
    r = client.post(f"/api/scope-changes/{login['id']}/decision", json={"decision": "yes"})
    assert r.status_code == 200
    ws = r.json()["project"]
    titles = {x["title"] for x in ws["requirements"] if x["category"] == "confirmed"}
    assert "Google login" in titles
    assert any(p["name"] == "Google login" for p in ws["pricing"])

    # reject the removal: admin dashboard stays in scope
    removal = next(c for c in ws["scope_changes"] if c["change_type"] == "remove")
    r = client.post(f"/api/scope-changes/{removal['id']}/decision", json={"decision": "no"})
    ws = r.json()["project"]
    titles = {x["title"] for x in ws["requirements"] if x["category"] == "confirmed"}
    assert "Admin dashboard" in titles

    # defer tracking
    tracking = next(c for c in ws["scope_changes"] if c["feature_name"] == "Live order tracking")
    client.post(f"/api/scope-changes/{tracking['id']}/decision", json={"decision": "later"})

    # a decided change cannot be applied twice
    r = client.post(f"/api/scope-changes/{login['id']}/decision", json={"decision": "yes"})
    assert r.status_code == 409

    # --- response 3: contradiction --------------------------------------
    r = client.post(f"/api/projects/{pid}/responses", json={
        "text": "Actually, my maximum budget is INR 35,000. The deliverables should include "
                "a home page, product catalogue and checkout page."})
    assert r.status_code == 201
    out = r.json()
    ws = out["project"]
    conflict = next((c for c in ws["conflicts"] if c["field"] == "budget"), None)
    assert conflict, "a budget contradiction must be surfaced, not silently overwritten"
    assert conflict["previous_value"] == "INR 40,000"
    assert conflict["response_id"] == out["response_id"]
    assert ws["budget_paise"] == 4_000_000, "unresolved conflict must not change the stored budget"

    r = client.post(f"/api/conflicts/{conflict['id']}/resolve", json={"choice": "accept_new"})
    assert r.status_code == 200
    ws = workspace(client, pid)
    assert ws["budget_paise"] == 3_500_000

    # deliverables extracted from the response
    texts = {d["text"] for d in ws["deliverables"]}
    assert "Product catalogue" in texts or any("catalogue" in t.lower() for t in texts)

    # --- pricing + optimisation -----------------------------------------
    r = client.post(f"/api/projects/{pid}/optimize")
    assert r.status_code == 200
    opt = r.json()
    assert opt["feasible"] is True
    assert opt["optimized_total_paise"] <= 3_500_000
    assert opt["essential_total_paise"] <= opt["optimized_total_paise"]
    assert isinstance(opt["reason"], str) and opt["reason"]

    # --- brief editing, approval, versions -------------------------------
    ws = workspace(client, pid)
    r = client.patch(f"/api/projects/{pid}/brief", json={
        "sections": {"overview": "Edited by hand for the client."},
        "edited_fields": ["overview"],
    })
    assert r.status_code == 200
    assert r.json()["sections"]["overview"] == "Edited by hand for the client."

    r = client.post(f"/api/projects/{pid}/brief/approve", json={"note": "Client approved on call"})
    assert r.status_code == 201
    approved = r.json()["version"]
    assert approved["status"] == "approved"
    assert set(approved["sections"]["client_questions"]) == {
        q["text"] for q in ws["questions"] if q["status"] == "open" and not q["dismissed"]
    }
    assert {item["category"] for item in approved["sections"]["open_requirements"]} <= {"missing", "unclear"}

    ws = workspace(client, pid)
    assert len(ws["versions"]) >= 2
    # a new client response must not rewrite the approved snapshot
    client.post(f"/api/projects/{pid}/responses", json={"text": "One more page please."})
    ws = workspace(client, pid)
    approved_now = next(v for v in ws["versions"] if v["id"] == approved["id"])
    assert approved_now["sections"]["overview"] == "Edited by hand for the client."
    assert approved_now["sections"]["client_questions"] == approved["sections"]["client_questions"]

    r = client.get(f"/api/projects/{pid}/versions/{approved['id']}/compare")
    assert r.status_code == 200
    assert "diff" in r.json()

    r = client.post(f"/api/projects/{pid}/versions/{approved['id']}/restore")
    assert r.status_code == 200


def test_removal_closes_the_question_it_created(client):
    p = client.post("/api/projects", json={
        "request_text": "Build a shop with an admin dashboard."}).json()
    admin_q = next(q for q in p["questions"] if q["field"] == "admin_scope")

    r = client.post(f"/api/projects/{p['id']}/responses", json={"text": "Remove the admin dashboard."})
    assert r.status_code == 201
    ws = client.get(f"/api/projects/{p['id']}").json()
    q = next(x for x in ws["questions"] if x["id"] == admin_q["id"])
    assert q["status"] == "open" and not q["answer"]

    change = next(c for c in ws["scope_changes"] if c["change_type"] == "remove")
    assert client.post(f"/api/scope-changes/{change['id']}/decision",
                       json={"decision": "yes"}).status_code == 200
    ws = client.get(f"/api/projects/{p['id']}").json()
    q = next(x for x in ws["questions"] if x["id"] == admin_q["id"])
    assert q["dismissed"] is True


def test_search_and_stats(client):
    client.post("/api/projects", json={"name": "Alpha rebuild", "request_text": "Need a blog."})
    client.post("/api/projects", json={"name": "Beta shop", "request_text": "Need a store."})
    r = client.get("/api/projects", params={"q": "Alpha"})
    names = [p["name"] for p in r.json()["projects"]]
    assert names == ["Alpha rebuild"]
    assert all("progress" in p["stats"] for p in r.json()["projects"])


def test_session_isolation(client):
    from fastapi.testclient import TestClient
    from app.main import app

    owner = client.post("/api/projects", json={"request_text": "Build a dashboard."}).json()
    pid = owner["id"]
    assert client.get(f"/api/projects/{pid}").status_code == 200

    with TestClient(app) as stranger:
        assert stranger.get(f"/api/projects/{pid}").status_code == 404
        assert stranger.get("/api/projects").json()["projects"] == []
        assert stranger.patch(f"/api/projects/{pid}", json={"name": "hacked"}).status_code == 404
        assert stranger.delete(f"/api/projects/{pid}").status_code == 404
        assert stranger.post(f"/api/projects/{pid}/optimize").status_code == 404


def test_validation_errors(client):
    # Oversized input and negative money are rejected before any work happens.
    huge = "x" * 9000
    assert client.post("/api/projects", json={"request_text": huge}).status_code == 422
    p = client.post("/api/projects", json={"request_text": "Build a site."}).json()
    assert client.post(f"/api/projects/{p['id']}/request", json={"text": "  "}).status_code == 422
    r = client.post(f"/api/projects/{p['id']}/pricing", json={"name": "X", "price_inr": -5})
    assert r.status_code == 422
    # A blank request still creates an empty project rather than crashing.
    empty = client.post("/api/projects", json={"request_text": ""})
    assert empty.status_code == 201 and empty.json()["requirements"] == []


def test_sample_project(client):
    r = client.post("/api/projects/sample")
    assert r.status_code == 201
    data = r.json()
    assert data["requirements"] and data["questions"] and data["brief"]


def test_manual_question_priority_and_answer(client):
    p = client.post("/api/projects", json={"request_text": "Build a portfolio website."}).json()
    pid = p["id"]
    q = client.post(
        f"/api/projects/{pid}/questions",
        json={"text": "Who manages DNS?", "field": "general", "priority": 5},
    )
    assert q.status_code == 201
    qid = q.json()["id"]
    assert q.json()["priority"] == 5

    ans = client.patch(f"/api/questions/{qid}", json={"answer": "Client manages Cloudflare DNS."})
    assert ans.status_code == 200
    assert ans.json()["status"] == "answered"
    assert ans.json()["answer"] == "Client manages Cloudflare DNS."

    cleared = client.patch(f"/api/questions/{qid}", json={"answer": ""})
    assert cleared.status_code == 200
    assert cleared.json()["status"] == "open"
    assert cleared.json()["answer"] == ""


def test_section11_clothing_ecommerce_workflow(client):
    req = (
        "Build a modern e-commerce website for my clothing business. Customers should be able to "
        "browse products and place orders. Do not include online payments right now, but we might add "
        "Razorpay later. I can provide product photos. My maximum budget is INR 40,000. I need it ASAP. "
        "An admin dashboard would be nice if the budget permits."
    )
    resp = (
        "Actually, my maximum budget is INR 35,000. Add live order tracking and a product search feature. "
        "I can provide all product descriptions. Complete the website within 30 days from approval."
    )
    r = client.post("/api/projects", json={"request_text": req})
    assert r.status_code == 201
    p = r.json()
    pid = p["id"]
    by_title = {x["title"]: x for x in p["requirements"]}
    assert by_title["E-commerce store"]["category"] == "confirmed"
    assert by_title["Online payments"]["category"] == "excluded"
    assert by_title["Admin dashboard"]["category"] == "unclear"
    assert p["budget_paise"] == 4_000_000
    assert any(x["field"] == "deadline" and x["category"] == "unclear" for x in p["requirements"])
    assert any(x["field"] == "content_ownership" and x["category"] == "confirmed" for x in p["requirements"])
    assert any(x["field"] == "payment_gateway" and x["category"] == "unclear" for x in p["requirements"])

    r1 = client.post(f"/api/projects/{pid}/responses", json={"text": resp})
    assert r1.status_code == 201
    ws = r1.json()["project"]
    assert any(c["field"] == "budget" and c["previous_value"] == "INR 40,000" for c in ws["conflicts"])
    adds = {c["feature_name"] for c in ws["scope_changes"] if c["change_type"] == "add"}
    assert "Live order tracking" in adds
    assert any(q["field"] == "deadline" and q["status"] == "answered" for q in ws["questions"])
