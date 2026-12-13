from app.services import rules


def test_trailing_exclusion_does_not_confirm_gateway_or_dashboard():
    text = "Keep Razorpay and the admin dashboard out of this phase."
    result = rules.extract(text)
    assert result.payment_provider == ""
    assert {(f.title, f.category) for f in result.findings if f.field in {"feature", "payment_gateway"}} == {
        ("Razorpay", "excluded"), ("Admin dashboard", "excluded"),
    }


def create(client, text):
    res = client.post("/api/projects", json={"name": "Intent test", "request_text": text})
    assert res.status_code == 201, res.text
    return res.json()


def reply(client, project, text):
    res = client.post(f"/api/projects/{project['id']}/responses", json={"text": text})
    assert res.status_code == 201, res.text
    return res.json()["project"]


def active(project, category, field=None):
    return [r for r in project["requirements"] if r["status"] == "active"
            and r["category"] == category and (field is None or r["field"] == field)]


def approve(client, project):
    res = client.post(f"/api/projects/{project['id']}/brief/approve", json={"note": "Client approved"})
    assert res.status_code == 201
    return res.json()["version"]


def assert_snapshot(project, saved):
    assert next(v for v in project["versions"] if v["id"] == saved["id"])["sections"] == saved["sections"]


def test_stripe_choice_and_replacement_of_agreed_provider(client):
    initial = create(client, "Build a shop. Use Stripe, not Razorpay.")
    assert [r["value"] for r in active(initial, "confirmed", "payment_gateway")] == ["Stripe"]
    assert [r["value"] for r in active(initial, "excluded", "payment_gateway")] == ["Razorpay"]
    old = create(client, "Build a shop with online payments. Use Razorpay.")
    saved = approve(client, old)
    after = reply(client, old, "Use Stripe, not Razorpay.")
    assert [r["value"] for r in active(after, "confirmed", "payment_gateway")] == ["Razorpay"]
    assert after["totals"] == old["totals"]
    change, = after["scope_changes"]
    assert (change["change_type"], change["proposed_scope"], change["decision"]) == ("modify", "Use Stripe", "pending")
    res = client.post(f"/api/scope-changes/{change['id']}/decision", json={"decision": "yes"})
    assert res.status_code == 200
    current = res.json()["project"]
    assert [r["value"] for r in active(current, "confirmed", "payment_gateway")] == ["Stripe"]
    assert current["totals"] == old["totals"]
    assert_snapshot(current, saved)


def test_deferred_and_conditional_gateways_are_not_priced(client):
    for text, intent, phase, condition in [
        ("Razorpay in phase 2.", "defer", "phase 2", ""),
        ("Razorpay only if the budget allows.", "conditional", "", "only if the budget allows"),
    ]:
        original = create(client, "Build a clothing e-commerce website.")
        current = reply(client, original, text)
        assert not active(current, "confirmed", "payment_gateway")
        assert current["pricing"] == original["pricing"]
        assert current["scope_changes"] == []
        provider, = active(current, "unclear", "payment_gateway")
        assert provider["quote"] == text and provider["origin"] == "scope_review"
        recorded = current["responses"][0]["analysis"]["scope_intents"]
        assert any((entry["item"], entry["intent"], entry["phase"], entry["condition"]) ==
                   ("Razorpay", intent, phase, condition) for entry in recorded)


def test_keep_dashboard_while_leaving_razorpay_out(client):
    original = create(client, "Build a website with an admin dashboard.")
    current = reply(client, original, "Keep the dashboard, but leave Razorpay out.")
    assert "Admin dashboard" in {r["title"] for r in active(current, "confirmed")}
    assert {r["title"] for r in active(current, "excluded")} == {"Razorpay"}
    assert current["scope_changes"] == []
    assert current["pricing"] == original["pricing"]


def test_gateway_mention_as_background_does_not_answer(client):
    original = create(client, "Build a website with online payments.")
    for mention in ("We’ve used Razorpay before.", "Razorpay."):
        current = reply(client, original, mention)
        assert not active(current, "confirmed", "payment_gateway")
        assert any(q["field"] == "payment_gateway" and q["status"] == "open" for q in current["questions"])
        assert current["scope_changes"] == []


def test_remove_stripe_without_rewriting_approved_scope(client):
    original = create(client, "Build a website with online payments. Use Stripe.")
    saved = approve(client, original)
    current = reply(client, original, "Remove Stripe from the approved scope.")
    assert current["totals"] == original["totals"]
    assert [r["value"] for r in active(current, "confirmed", "payment_gateway")] == ["Stripe"]
    change, = current["scope_changes"]
    assert (change["feature_name"], change["change_type"], change["decision"]) == ("Stripe", "remove", "pending")
    assert_snapshot(current, saved)
    res = client.post(f"/api/scope-changes/{change['id']}/decision", json={"decision": "yes"})
    assert res.status_code == 200
    after = res.json()["project"]
    assert not active(after, "confirmed", "payment_gateway")
    assert any(r["value"] == "Stripe" for r in active(after, "excluded", "payment_gateway"))


CLOTHING_REPLY = (
    "Customers will place orders with Cash on Delivery. I will write the product descriptions. "
    "Keep Razorpay and the admin dashboard out of this phase. The maximum budget is ₹35,000. Use Vercel for hosting."
)


def test_clothing_reply_updates_draft_only_and_leaves_budget_conflict_open(client):
    original = create(client, "Build a clothing e-commerce store where customers can browse products and place orders. The maximum budget is ₹40,000.")
    saved = approve(client, original)
    price = original["pricing"][0]
    res = client.patch(f"/api/pricing/{price['id']}", json={"price_inr": 12345})
    assert res.status_code == 200
    current = reply(client, original, CLOTHING_REPLY)
    sections = current["brief"]["sections"]
    assert current["analysis_model"] == "rules-engine"
    assert current["budget_paise"] == 4_000_000 and sections["budget"] == "INR 40,000"
    assert sections["budget_conflict"] == {"previous": "INR 40,000", "proposed": "INR 35,000"}
    assert sections["hosting"] == "Vercel" and sections["content_ownership"] == "I will write the product descriptions."
    assert any(f["value"] == "Cash on delivery" for f in sections["confirmed_requirements"])
    assert set(sections["out_of_scope"]) >= {"Razorpay", "Admin dashboard"}
    assert not active(current, "confirmed", "payment_gateway")
    excluded = {"Razorpay", "Online payments", "Admin dashboard"}
    assert not excluded.intersection(c["feature_name"] for c in current["scope_changes"])
    assert not excluded.intersection(f["name"] for f in current["pricing"] if f["included"])
    assert not excluded.intersection(d["text"] for d in current["deliverables"])
    assert next(f for f in current["pricing"] if f["id"] == price["id"])["price_paise"] == 1_234_500
    assert_snapshot(current, saved)


def test_ai_cannot_promote_excluded_items_or_settle_ambiguous_disagreement(client, monkeypatch):
    from app.services import ai
    from app.services.extraction import analyze

    monkeypatch.setattr(ai, "is_configured", lambda: True)
    monkeypatch.setattr(ai, "review_unclear_requirements", lambda *args: [])
    monkeypatch.setattr(ai, "review_questions", lambda candidates, *args, **kwargs: {
        "reviews": [{"id": c["id"], "decision": "already_answered",
                     "evidence_quote": "Keep Razorpay and the admin dashboard out of this phase."}
                    for c in candidates],
    })
    monkeypatch.setattr(ai, "extract_requirements", lambda *args, **kwargs: [
        {"title": "Website", "field": "feature", "quote": "Build a website"},
        {"title": "Online payments", "field": "feature", "quote": "with online payments"},
        {"title": "Razorpay", "field": "payment_gateway", "value": "Razorpay", "quote": "Razorpay", "intent": "include"},
        {"title": "Admin dashboard", "field": "feature", "quote": "admin dashboard", "intent": "include"},
    ])
    original = create(client, "Build a website with online payments.")
    current = reply(client, original, "Keep Razorpay and the admin dashboard out of this phase.")
    assert not active(current, "confirmed", "payment_gateway")
    assert not current["scope_changes"]
    assert any(q["field"] == "payment_gateway" and q["status"] == "open" for q in current["questions"])

    monkeypatch.setattr(ai, "extract_requirements", lambda *args, **kwargs: [
        {"title": "Admin dashboard", "field": "feature", "quote": "admin dashboard", "intent": "unclear"},
    ])
    ex, diagnostic = analyze("The product includes an admin dashboard.")
    assert diagnostic["ai_status"] == "ok"
    assert not ex.has_admin
    assert [f.category for f in ex.findings if f.title == "Admin dashboard"] == ["unclear"]


def test_shared_trailing_exclusion_does_not_reach_other_clauses():
    text = "Add a contact form and keep Razorpay and the admin dashboard out of this phase, but add live chat."
    categories = {f.title: f.category for f in rules.extract(text).findings}
    assert categories["Razorpay"] == categories["Admin dashboard"] == "excluded"
    assert categories["Contact form"] == categories["Live chat"] == "confirmed"


def test_separately_named_websites_bill_once_each_and_share_payment_exclusion(client):
    project = create(client, "Build two separate websites: one for a bakery with a menu, and another for a gym "
                     "with a class schedule. The combined budget is ₹60,000. Neither site needs payments.")
    assert {row["name"] for row in project["pricing"] if row["included"]} == {"Bakery website", "Gym website"}
    assert {row["text"] for row in project["deliverables"] if row["origin"] == "confirmed"} == {
        "Bakery website", "Gym website",
    }
    excluded, = active(project, "excluded")
    assert excluded["title"] == "Online payments"
    assert excluded["quote"] == "Neither site needs payments."


def test_reanalysis_clears_legacy_collective_website_estimate(client):
    from app.db import SessionLocal
    from app.models import Deliverable, PricingFeature

    project = create(client, "Build two separate websites: one for a bakery and another for a gym. Neither site needs payments.")
    saved = approve(client, project)
    with SessionLocal() as db:
        db.add(Deliverable(project_id=project["id"], text="Neither website", origin="confirmed"))
        db.add(PricingFeature(project_id=project["id"], name="Neither website", price_paise=1_200_000))
        db.commit()

    res = client.post(f"/api/projects/{project['id']}/reanalyze")
    assert res.status_code == 200
    current = res.json()
    assert {row["name"] for row in current["pricing"] if row["included"]} == {"Bakery website", "Gym website"}
    assert all(row["text"] != "Neither website" for row in current["deliverables"])
    assert_snapshot(current, saved)


def test_document_exclusion_closes_question_without_removing_applications(client):
    project = create(client, "Build a school admissions website. Parents need to submit applications. "
                     "The school will provide all content. We haven’t decided whether parents should upload "
                     "documents. The budget is ₹45,000.")
    question, = [q for q in project["questions"] if "upload" in q["text"].lower()]
    assert question["status"] == "open"
    current = reply(client, project, "No document uploads in this version. Collect only the parent "
                    "name and contact details. The school supplies all the content.")
    upload = next(q for q in current["questions"] if q["id"] == question["id"])
    assert upload["status"] == "answered"
    assert upload["answer_quote"] == "No document uploads in this version."
    assert "Document upload" in {r["title"] for r in active(current, "excluded")}
    assert "Document upload" not in {r["title"] for r in active(current, "unclear")}
    assert all("upload" not in row["name"].lower() for row in current["pricing"] if row["included"])
    assert "Application submission" in {r["title"] for r in active(current, "confirmed")}


def test_document_exclusion_retires_equivalent_ai_label(client, monkeypatch):
    from app.services import ai

    monkeypatch.setattr(ai, "is_configured", lambda: True)
    monkeypatch.setattr(ai, "extract_requirements", lambda source, **kwargs: [{
        "field": "scope_detail", "title": "Document upload capability", "value": "Undecided",
        "category": "unclear", "quote": "We haven’t decided whether parents should upload documents.",
        "intent": "unclear",
    }] if not source.startswith("No document") else [{
        "field": "feature", "title": "Document upload exclusion", "category": "excluded",
        "quote": "No document uploads in this version.", "intent": "exclude",
    }])
    monkeypatch.setattr(ai, "review_unclear_requirements", lambda *args: [])
    monkeypatch.setattr(ai, "review_questions", lambda *args, **kwargs: {"reviews": []})
    project = create(client, "Build a school admissions website. Parents need to submit applications. "
                     "We haven’t decided whether parents should upload documents.")
    assert any("Document upload" in r["title"] for r in active(project, "unclear"))
    question, = [q for q in project["questions"] if "upload" in q["text"].lower()]
    current = reply(client, project, "No document uploads in this version.")
    assert not any("upload" in r["title"].lower() for r in active(current, "unclear"))
    assert "Document upload" in {r["title"] for r in active(current, "excluded")}
    assert next(q for q in current["questions"] if q["id"] == question["id"])["status"] == "answered"


def test_structured_cash_on_delivery_closes_both_payment_question_types(client):
    project = create(client, "Build an e-commerce store. Customers can browse products and place orders. "
                     "Do not include online payments right now. The maximum budget is ₹40,000.")
    payment, = [q for q in project["questions"] if q["field"] == "order_payment_method"]
    added = client.post(f"/api/projects/{project['id']}/questions", json={
        "text": "How should customers complete their orders (e.g., Cash on Delivery or bank transfer)?",
        "field": "order_flow",
        "priority": 4,
    })
    assert added.status_code == 201
    current = reply(client, project, CLOTHING_REPLY)
    answers = {q["id"]: q for q in current["questions"] if q["status"] == "answered"}
    assert answers[payment["id"]]["answer"] == "Cash on delivery"
    assert answers[added.json()["id"]]["answer"] == "Cash on delivery"
    assert len(active(current, "confirmed", "order_payment_method")) == 1
    assert not active(current, "confirmed", "payment_gateway")
    assert current["budget_paise"] == 4_000_000
    assert current["brief"]["sections"]["budget_conflict"]["proposed"] == "INR 35,000"
