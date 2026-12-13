"""Regression tests for AI-led analysis, pricing, and question review."""
from __future__ import annotations

from app.services import ai, extraction, questions, rules

BAKERY_PROMPT = (
    "Build a 4-page bakery website with a product catalogue, a contact form, and mobile support. "
    "We will provide the photos. Our budget is ₹40,000. Add online checkout only if budget allows."
)


def test_bakery_prompt_ai_analysis(client, monkeypatch):
    # Simulate AI returning "Bakery website" + confirmed items + conditional checkout
    monkeypatch.setattr(ai, "is_configured", lambda: True)
    monkeypatch.setattr(
        ai,
        "extract_requirements",
        lambda text, context="": [
            {"title": "Bakery website", "field": "feature", "category": "confirmed", "quote": "bakery website"},
            {"title": "Product catalogue", "field": "feature", "category": "confirmed", "quote": "product catalogue"},
            {"title": "Contact form", "field": "feature", "category": "confirmed", "quote": "contact form"},
            {"title": "Mobile support", "field": "feature", "category": "confirmed", "quote": "mobile support"},
            {"title": "Checkout flow", "field": "feature", "category": "confirmed", "quote": "online checkout"},
            {"title": "Page count", "field": "page_count", "value": "4", "quote": "4-page bakery website"},
            {"title": "Content ownership", "field": "content_ownership", "value": "We will provide the photos", "quote": "We will provide the photos."},
            {"title": "Budget", "field": "budget", "value": "₹40,000", "quote": "Our budget is ₹40,000."},
        ] if text == BAKERY_PROMPT else [
            {"title": "Budget", "field": "budget", "value": "₹35,000", "quote": "Our budget is now ₹35,000."},
            {"title": "Checkout flow", "field": "feature", "quote": "Include online checkout."},
        ],
    )
    monkeypatch.setattr(ai, "review_unclear_requirements", lambda *args: [])
    monkeypatch.setattr(ai, "review_questions", lambda cands, text, context="", **kwargs: [
        {"id": c["id"], "decision": "keep", "priority": c["default_priority"], "reason": "Valid open gap."}
        for c in cands
    ])

    r = client.post("/api/projects", json={"request_text": BAKERY_PROMPT})
    assert r.status_code == 201
    p = r.json()
    pid = p["id"]

    # Budget and totals
    assert p["budget_paise"] == 4_000_000
    pricing_by_name = {pr["name"]: pr for pr in p["pricing"]}
    assert "Bakery website" in pricing_by_name
    assert "Website" not in pricing_by_name
    assert pricing_by_name["Bakery website"]["price_paise"] == 1_200_000  # ₹12,000
    assert pricing_by_name["Product catalogue"]["price_paise"] == 600_000  # ₹6,000
    assert pricing_by_name["Contact form"]["price_paise"] == 150_000       # ₹1,500
    assert pricing_by_name["Mobile support"]["price_paise"] == 900_000     # ₹9,000
    assert "Checkout flow" not in pricing_by_name
    assert p["totals"]["total_paise"] == 2_850_000  # ₹28,500

    # Checkout must be conditional/unclear (downgraded by semantic gate)
    by_title = {req["title"]: req for req in p["requirements"]}
    assert by_title["Bakery website"]["category"] == "confirmed"
    assert by_title["Checkout flow"]["category"] == "unclear"

    # No questions re-asking budget, page_count, or content_ownership
    q_fields = {q["field"] for q in p["questions"]}
    assert "budget" not in q_fields
    assert "page_count" not in q_fields
    assert "content_ownership" not in q_fields

    # Checkout question ranks above cosmetic preferences (priority >= 4 > design_direction/hosting 3)
    checkout_q = next(q for q in p["questions"] if "Checkout flow" in q["text"])
    assert checkout_q["priority"] >= 4

    # Brief and deliverables contain one website
    deliv_texts = [d["text"] for d in p["deliverables"]]
    assert deliv_texts.count("Bakery website") == 1
    assert "Website" not in deliv_texts
    assert "Checkout flow" not in deliv_texts

    # Save approved snapshot
    app_r = client.post(f"/api/projects/{pid}/brief/approve", json={"note": "v1 approved"})
    assert app_r.status_code == 201
    v1_id = app_r.json()["version"]["id"]

    # Follow-up reply
    reply = "Our budget is now ₹35,000. Include online checkout. We’ll keep supplying the photos."
    r2 = client.post(f"/api/projects/{pid}/responses", json={"text": reply})
    assert r2.status_code == 201
    ws = r2.json()["project"]

    # Budget conflict surfaced, not silently overwritten
    assert any(c["field"] == "budget" and c["previous_value"] == "INR 40,000" and c["new_value"] == "INR 35,000"
               for c in ws["conflicts"])
    assert ws["budget_paise"] == 4_000_000

    # Checkout is a pending scope change, NOT priced yet, and checkout question is linked/resolved
    checkout_sc = next(c for c in ws["scope_changes"] if c["feature_name"] == "Checkout flow")
    assert checkout_sc["decision"] == "pending"
    assert not any(pr["name"] == "Checkout flow" for pr in ws["pricing"])
    checkout_qs = [q for q in ws["questions"] if "Checkout flow" in q["text"]]
    assert len(checkout_qs) == 1
    assert checkout_qs[0]["status"] == "answered"

    # Approved snapshot stays intact
    v1 = next(v for v in ws["versions"] if v["id"] == v1_id)
    assert v1["sections"]["budget"] == "INR 40,000"


def test_reply_referring_to_the_website_does_not_create_second_site(client):
    r = client.post("/api/projects", json={"request_text": BAKERY_PROMPT})
    pid = r.json()["id"]
    r2 = client.post(
        f"/api/projects/{pid}/responses",
        json={"text": "We need the website within 30 days from approval."},
    )
    assert r2.status_code == 201
    ws = r2.json()["project"]
    assert not any(
        sc["change_type"] == "add" and "website" in sc["feature_name"].lower()
        for sc in ws["scope_changes"]
    )
    assert len([pr for pr in ws["pricing"] if "website" in pr["name"].lower()]) == 1


def test_two_genuinely_separate_websites_stay_separate(client):
    r = client.post(
        "/api/projects",
        json={"request_text": "Build a marketing website and a separate wholesale website."},
    )
    assert r.status_code == 201
    p = r.json()
    site_titles = [req["title"] for req in p["requirements"] if req["field"] == "feature" and "website" in req["title"].lower()]
    assert len(site_titles) == 2
    assert len([pr for pr in p["pricing"] if "website" in pr["name"].lower()]) == 2


def test_reanalysis_preserves_manual_price_and_approved_snapshot(client):
    r = client.post("/api/projects", json={"request_text": BAKERY_PROMPT})
    p = r.json()
    pid = p["id"]
    bakery_price_row = next(pr for pr in p["pricing"] if pr["name"] == "Bakery website")
    client.patch(f"/api/pricing/{bakery_price_row['id']}", json={"price_inr": 18000})
    app_r = client.post(f"/api/projects/{pid}/brief/approve", json={"note": "Locked"})
    v1_id = app_r.json()["version"]["id"]

    # Re-analyze
    r2 = client.post(f"/api/projects/{pid}/reanalyze")
    assert r2.status_code == 200
    ws = r2.json()
    bakery_after = next(pr for pr in ws["pricing"] if pr["name"] == "Bakery website")
    assert bakery_after["price_paise"] == 1_800_000
    assert any(v["id"] == v1_id for v in ws["versions"])


def test_explicit_vs_conditional_dates():
    ex1 = rules.extract("The delivery deadline is January 15, 2027.")
    dl1 = next(f for f in ex1.findings if f.field == "deadline")
    assert dl1.category == "confirmed"
    assert ex1.deadline_text

    ex2 = rules.extract("January 15 if the photos arrive.")
    dl2 = next(f for f in ex2.findings if f.field == "deadline")
    assert dl2.category == "unclear"
    assert ex2.deadline_text == ""


def test_checklist_links_concrete_questions_to_requested_features(client, monkeypatch):
    monkeypatch.setattr(ai, "is_configured", lambda: False)
    request = (
        "Build an online store where customers can browse products and use a shopping cart. "
        "Add an admin dashboard and order tracking. No online payments. "
        "Customers must create an account to place an order."
    )
    response = client.post("/api/projects", json={"request_text": request})
    assert response.status_code == 201
    project = response.json()
    by_field = {q["field"]: q for q in project["questions"]}
    requirements = {r["id"]: r for r in project["requirements"]}
    for field, expected in {
        "product_variants": "Product catalogue",
        "admin_access": "Admin dashboard",
        "tracking_updates": "Live order tracking",
    }.items():
        assert requirements[by_field[field]["requirement_id"]]["title"] == expected
    assert "refund_workflow" not in by_field
    assert "guest_checkout" not in by_field
    assert "hand over" in by_field["definition_of_done"]["text"]


def test_question_review_fallback_and_protected_dismissal_guard(monkeypatch):
    cands = [
        {"id": "C1", "field": "budget", "text": "What is the maximum budget?", "priority": 5, "status": "open"},
        {"id": "C2", "field": "hosting", "text": "Who provides hosting?", "priority": 3, "status": "open"},
    ]
    # 1. Timeout / exception -> keeps defaults
    monkeypatch.setattr(ai, "is_configured", lambda: True)
    monkeypatch.setattr(ai, "review_questions", lambda *a, **kw: (_ for _ in ()).throw(ai.AIUnavailable("timeout")))
    kept, diag = questions.review_and_filter(cands, "Build a website.")
    assert diag["review_status"] == "fallback"
    assert len(kept) == 2 and kept[0]["priority"] == 5

    # 2. Unsupported dismissal of protected budget question -> blocked
    monkeypatch.setattr(
        ai,
        "review_questions",
        lambda *a, **kw: [
            {"id": "C1", "decision": "not_applicable", "priority": 1, "reason": "Skip", "evidence_quote": "Build a website."},
            {"id": "C2", "decision": "keep", "priority": 2, "reason": "Nice to know"},
        ],
    )
    kept2, diag2 = questions.review_and_filter(cands, "Build a website.")
    assert diag2["review_status"] == "ok"
    assert any(q["id"] == "C1" for q in kept2)


def test_monday_conditional_and_confirmed_launch_targets(client):
    # 1. Conditional Monday -> conditional launch target, no confirmed deadline
    r1 = client.post("/api/projects", json={"request_text": "Launch Monday if photos arrive"})
    assert r1.status_code == 201
    p1 = r1.json()
    assert p1["brief"]["sections"]["deadline"] == "To be confirmed"
    assert any("Monday" in d and "if photos arrive" in d for d in p1["brief"]["sections"]["outstanding_decisions"])
    dl1 = [x for x in p1["requirements"] if x["field"] == "deadline"]
    assert len(dl1) == 1 and dl1[0]["category"] == "unclear"
    assert "Monday" in dl1[0]["value"] and "if photos arrive" in dl1[0]["value"]

    # 2. Plain Launch Monday -> confirmed Monday
    r2 = client.post("/api/projects", json={"request_text": "Launch Monday"})
    assert r2.status_code == 201
    p2 = r2.json()
    assert p2["brief"]["sections"]["deadline"] == "Launch Monday"
    dl2 = [x for x in p2["requirements"] if x["field"] == "deadline"]
    assert len(dl2) == 1 and dl2[0]["category"] == "confirmed"

    # 3. Confirmed delivery deadline + separate conditional launch target
    r3 = client.post(
        "/api/projects",
        json={"request_text": "Delivery deadline: January 15, 2027. Launch Monday if photos arrive."},
    )
    assert r3.status_code == 201
    p3 = r3.json()
    assert p3["brief"]["sections"]["deadline"] == "January 15, 2027"
    assert any("Monday" in d and "if photos arrive" in d for d in p3["brief"]["sections"]["outstanding_decisions"])
    dl3 = [x for x in p3["requirements"] if x["field"] == "deadline"]
    assert any(x["category"] == "confirmed" and x["value"] == "January 15, 2027" for x in dl3)
    assert any(x["category"] == "unclear" and "Monday" in x["value"] and "if photos arrive" in x["value"] for x in dl3)


def test_clarification_ai_added_reply_match_and_unchanged_rerun(client, monkeypatch):
    monkeypatch.setattr(ai, "is_configured", lambda: True)
    monkeypatch.setattr(
        ai,
        "extract_requirements",
        lambda text, context="": [
            {"title": "Document upload capability", "field": "feature", "category": "unclear", "quote": "upload documents"},
        ],
    )
    monkeypatch.setattr(
        ai,
        "review_questions",
        lambda cands, text, context="", **kwargs: {
            "reviews": [
                {"id": c["id"], "decision": "keep", "priority": c["default_priority"], "reason": "Open gap."}
                for c in cands
            ],
            "added_questions": [
                {
                    "text": "Where should submitted parent applications be stored or sent?",
                    "field": "integrations",
                    "priority": 5,
                    "reason": "Application destination affects architecture.",
                    "evidence_quote": "Parents will submit applications.",
                },
                {
                    "text": "Fabricated question with fake quote?",
                    "field": "other",
                    "priority": 5,
                    "reason": "Should be rejected.",
                    "evidence_quote": "nonexistent substring",
                },
            ],
        },
    )

    r = client.post(
        "/api/projects",
        json={"request_text": "Build a school admissions site. Parents will submit applications. We haven’t decided whether they should upload documents."},
    )
    assert r.status_code == 201
    p = r.json()
    pid = p["id"]
    q_texts = [q["text"] for q in p["questions"]]
    assert "Where should submitted parent applications be stored or sent?" in q_texts
    assert "Fabricated question with fake quote?" not in q_texts

    # Reply answers the document upload question via match_reply_answers
    monkeypatch.setattr(
        ai,
        "review_questions",
        lambda cands, text, context="", **kwargs: {
            "reviews": [
                {
                    "id": c["id"],
                    "decision": "already_answered" if "Document upload" in c["text"] else "keep",
                    "priority": c["default_priority"],
                    "reason": "Client excluded document uploads.",
                    "evidence_quote": "No document uploads; collect only names and contact details." if "Document upload" in c["text"] else "",
                }
                for c in cands
            ],
            "added_questions": [],
        },
    )
    r_rep = client.post(
        f"/api/projects/{pid}/responses",
        json={"text": "No document uploads; collect only names and contact details."},
    )
    assert r_rep.status_code == 201
    ws = r_rep.json()["project"]
    open_after = [q for q in ws["questions"] if q["status"] == "open"]
    assert not any("Document upload" in q["text"] for q in open_after)
    assert any("Document upload" in a["text"] for a in r_rep.json()["answered"])

    # Re-run without changing input -> preserves existing questions
    r_same = client.post(f"/api/projects/{pid}/reanalyze")
    assert r_same.status_code == 200
    assert r_same.json()["diagnostic"]["question_review"]["review_status"] == "preserved_unchanged"
    assert [q["text"] for q in r_same.json()["questions"] if q["status"] == "open"] == [q["text"] for q in open_after]

    # Simulate AI failure on re-run -> fallback keeps essential unanswered questions without duplicates
    monkeypatch.setattr(ai, "extract_requirements", lambda *a, **kw: (_ for _ in ()).throw(ai.AIUnavailable("outage")))
    r_fail = client.post(f"/api/projects/{pid}/reanalyze")
    assert r_fail.status_code == 200
    fb_open = [q for q in r_fail.json()["questions"] if q["status"] == "open"]
    assert len(fb_open) == len({q["text"] for q in fb_open})
    assert {"budget", "deadline", "acceptance_criteria"} <= {q["field"] for q in fb_open}
