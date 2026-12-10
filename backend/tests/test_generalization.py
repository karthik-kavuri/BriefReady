"""Unseen requests: the extractor must generalise, not memorise one sample.

These cases deliberately differ in domain, phrasing and budget format from the
official Round 2 scenario. The assertions are invariants, not golden strings.
"""
from __future__ import annotations

import pytest

from app.services.rules import extract

REQUESTS = [
    "Build a booking system for my salon with SMS reminders. Budget 2 lakh. Launch by next month.",
    "I need a portfolio website with a blog. I'll write all the copy myself. No online payments.",
    "We run a restaurant and need a menu site with table reservations and online ordering.",
    "Create a mobile app for tracking daily workouts, with login and progress charts.",
    "We need an internal dashboard that shows sales by region. It must connect to our existing ERP.",
    "Launch a landing page for our SaaS product with a newsletter signup. Budget around 25k.",
    "Build a real-estate listings website with search filters and an admin area to manage listings.",
    "I want a simple website for my law firm. Not sure about the budget yet.",
    "Set up an online store for handmade jewellery. We already use Shopify.",
    "Design a one-page site for a music festival with a countdown and ticket links. Need it by 15 March 2027.",
    "We need a donation page for our NGO with monthly giving. Use Stripe.",
    "Build a fitness coaching platform with video lessons, subscriptions and member profiles. We might add live classes later.",
]


@pytest.mark.parametrize("source", REQUESTS)
def test_every_claim_has_an_exact_quote(source):
    ex = extract(source)
    for f in ex.findings:
        if f.category == "missing":
            assert not f.quote
            continue
        assert f.quote, (source, f.title)
        assert source[f.start:f.end] == f.quote, (source, f)


@pytest.mark.parametrize("source", REQUESTS)
def test_missing_decisions_stay_relevant(source):
    ex = extract(source)
    fields = {f.field for f in ex.findings if f.category == "missing"}
    active_titles = {f.title for f in ex.findings if f.category != "excluded"}

    if "Online payments" not in active_titles:
        assert "payment_gateway" not in fields, source
    if "Admin dashboard" not in active_titles:
        assert "admin_scope" not in fields, source
    if "Mobile support" not in active_titles and "Mobile app" not in active_titles:
        assert "mobile_platform" not in fields, source


@pytest.mark.parametrize(
    ("source", "paise"),
    [
        ("The budget is INR 40,000.", 4_000_000),
        ("Budget: 50k", 5_000_000),
        ("We can spend 1.2 lakh", 12_000_000),
        ("Total budget 2 crore", 2_000_000_000),
        ("Our budget is 75,000 rupees", 7_500_000),
        ("budget is Rs. 30,000", 3_000_000),
        ("Maximum budget INR 1,50,000", 15_000_000),
    ],
)
def test_budget_formats_are_parsed(source, paise):
    ex = extract(source)
    assert ex.budget_paise == paise
    budget = next(f for f in ex.findings if f.field == "budget")
    assert budget.quote and source[budget.start:budget.end] == budget.quote


def test_content_owner_from_write_wording():
    ex = extract("A portfolio with a blog. I'll write all the copy myself.")
    row = next(f for f in ex.findings if f.field == "content_ownership")
    assert row.category == "confirmed" and row.value == "Client"
