"""The rules engine must generalise, not memorise the sample project."""
from app.services.rules import extract


def cats(ex, category):
    return {f.title for f in ex.findings if f.category == category}


def test_unseen_request_is_handled():
    ex = extract("I need a booking system for my salon with SMS reminders. Budget 2 lakh. Launch by next month.")
    titles = cats(ex, "confirmed")
    assert "Booking system" in titles
    assert ex.budget_paise == 20_000_000
    assert ex.deadline_text


def test_missing_decisions_are_relevant_only():
    ex = extract("Build a portfolio site.")
    missing = {f.field for f in ex.findings if f.category == "missing"}
    assert "budget" in missing and "deadline" in missing
    # No payments were requested, so a payment-gateway question is noise.
    assert "payment_gateway" not in missing
    assert "admin_scope" not in missing


def test_negated_feature_is_not_a_deliverable():
    ex = extract("We do not need Google login. Build a blog with search.")
    assert "Google login" in ex.excluded
    assert "Google login" not in cats(ex, "confirmed")
    assert "Blog" in cats(ex, "confirmed")


def test_conditional_feature_is_unclear():
    ex = extract("We might add live chat later. Need a landing page now.")
    chat = [f for f in ex.findings if f.title == "Live chat"]
    assert chat and chat[0].category == "unclear"
    assert "Landing page" in cats(ex, "confirmed")


def test_content_and_hosting_owner_resolved_per_clause():
    ex = extract("You will handle hosting; I will send the copy and photos.")
    owners = {f.field: f.value for f in ex.findings if f.category == "confirmed"}
    assert owners.get("hosting") == "Builder"
    assert owners.get("content_ownership") == "Client"


def test_vague_terms_flagged_with_evidence():
    ex = extract("Make it modern, professional and fast.")
    unclear = cats(ex, "unclear")
    assert any("modern" in t for t in unclear)
    assert any("professional" in t for t in unclear)


def test_approximate_budget_is_not_confirmed():
    ex = extract("Budget is around 50k, flexible.")
    budget = [f for f in ex.findings if f.field == "budget"][0]
    assert budget.category == "unclear"


def test_deadline_keeps_the_approval_anchor():
    ex = extract("We need the build within 30 days from approval.")
    assert ex.deadline_text == "within 30 days from approval"


def test_one_question_per_field_prefers_client_wording():
    from app.services.questions import generate

    ex = extract("Build a modern portfolio site. I need it quickly.")
    qs = generate(ex)
    fields = [q["field"] for q in qs]
    assert len(fields) == len(set(fields)), fields
    design = next(q for q in qs if q["field"] == "design_direction")
    assert "modern" in design["text"].lower()
