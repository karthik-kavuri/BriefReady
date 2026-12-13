"""Model findings drive scope, while the server guards evidence and prices."""
from app.services import ai, rules
from app.services.extraction import analyze, validate_model_findings


def test_successful_model_analysis_skips_deterministic_extraction(monkeypatch):
    source = 'Build two websites. Both sites should have no online payments.'
    monkeypatch.setattr(ai, 'is_configured', lambda: True)
    monkeypatch.setattr(ai, 'extract_requirements', lambda _: [
        {'title': 'Online payments', 'field': 'payment_gateway', 'category': 'excluded',
         'value': 'none', 'quote': 'Both sites should have no online payments.'},
    ])

    def unexpected(_):
        raise AssertionError('Rules ran despite a successful model response')

    monkeypatch.setattr(rules, 'extract', unexpected)
    extraction, diagnostic = analyze(source)
    assert diagnostic['engine'] == 'ai'
    assert [(f.field, f.category) for f in extraction.findings if f.quote] == [('feature', 'excluded')]
    assert not extraction.has_payments


def test_model_omission_does_not_erase_collective_no_payments_clause():
    source = "Build a bakery website and a gym website. Neither site needs payments."
    extraction, _ = validate_model_findings(source, [
        {"title": "Bakery website", "field": "feature", "quote": "Build a bakery website"},
        {"title": "Gym website", "field": "feature", "quote": "a gym website"},
    ])
    excluded, = [f for f in extraction.findings if f.category == "excluded"]
    assert excluded.title == "Online payments"
    assert excluded.quote == "Neither site needs payments."
    assert source[excluded.start:excluded.end] == excluded.quote
    assert not extraction.has_payments


def test_model_labels_keep_named_sites_and_booking_is_priced_once(client, monkeypatch):
    source = 'Build a clinic website with appointment booking. Show the clinic hours.'
    monkeypatch.setattr(ai, 'is_configured', lambda: True)
    monkeypatch.setattr(ai, 'extract_requirements', lambda _: [
        {'title': 'Clinic website', 'field': 'feature', 'quote': 'Build a clinic website'},
        {'title': 'Appointment booking', 'field': 'feature', 'quote': 'with appointment booking'},
        {'title': 'Booking system', 'field': 'feature', 'quote': 'with appointment booking'},
        {'title': 'Opening hours', 'field': 'scope_detail', 'value': 'clinic hours', 'quote': 'Show the clinic hours.'},
    ])
    monkeypatch.setattr(ai, 'review_questions', lambda *args, **kwargs: {'reviews': []})
    response = client.post('/api/projects', json={'request_text': source})
    assert response.status_code == 201
    project = response.json()
    assert {p['name'] for p in project['pricing']} == {'Clinic website', 'Booking system'}
    assert any('clinic hours' in r['value'] for r in project['brief']['sections']['confirmed_requirements'])


def test_provider_replacement_does_not_mean_remove_payment_feature():
    source = 'Use Razorpay instead of Stripe for online payments.'
    extraction, _ = validate_model_findings(source, [
        {'title': 'Razorpay', 'field': 'payment_gateway', 'value': 'Razorpay', 'quote': source, 'intent': 'replace'},
        {'title': 'Stripe', 'field': 'payment_gateway', 'value': 'Stripe', 'quote': source, 'intent': 'exclude'},
        {'title': 'Online payments', 'field': 'feature', 'quote': source, 'intent': 'exclude'},
    ])
    assert extraction.payment_provider == 'Razorpay'
    assert not any(f.title == 'Online payments' and f.category == 'excluded' for f in extraction.findings)


def test_explicit_document_exclusion_cannot_be_left_unclear():
    source = 'Skip document uploads at launch.'
    extraction, _ = validate_model_findings(source, [
        {'title': 'Document upload feature', 'field': 'feature', 'category': 'unclear',
         'quote': source, 'intent': 'defer', 'phase': 'launch'},
    ])
    assert [(f.title, f.category) for f in extraction.findings if f.quote] == [('Document upload', 'excluded')]


def test_coordinated_exclusion_keeps_both_named_items_in_the_brief():
    source = 'Leave checkout and online payments out of the first release.'
    extraction, _ = validate_model_findings(source, [
        {'title': 'Checkout and online payments', 'field': 'feature', 'category': 'excluded',
         'quote': source, 'intent': 'exclude'},
    ])
    assert [(f.title, f.category) for f in extraction.findings if f.quote] == [
        ('Checkout and online payments', 'excluded'),
    ]


def test_changed_budget_marked_unclear_by_model_still_surfaces_conflict(client, monkeypatch):
    project = client.post('/api/projects', json={
        'request_text': 'Build a website. Our maximum budget is ₹38,000.',
    }).json()
    reply = 'We can spend at most ₹32,000 for launch.'
    monkeypatch.setattr(ai, 'is_configured', lambda: True)
    monkeypatch.setattr(ai, 'extract_requirements', lambda *args, **kwargs: [
        {'title': 'Launch budget', 'field': 'budget', 'category': 'unclear',
         'quote': reply, 'value': 'INR 32,000, conflicting with the agreed budget'},
    ])
    monkeypatch.setattr(ai, 'review_questions', lambda *args, **kwargs: {'reviews': []})
    monkeypatch.setattr(ai, 'review_unclear_requirements', lambda *args: [])
    response = client.post(f"/api/projects/{project['id']}/responses", json={'text': reply})
    assert response.status_code == 201
    current = response.json()['project']
    assert current['budget_paise'] == 3_800_000
    assert any(row['status'] == 'open' and row['new_value'] == 'INR 32,000' for row in current['conflicts'])


def test_ai_cod_evidence_closes_payment_method_alias(client, monkeypatch):
    source = 'Build a store and let customers place orders. No online payments.'
    project = client.post('/api/projects', json={'request_text': source}).json()
    added = client.post(f"/api/projects/{project['id']}/questions", json={
        'text': 'How should customers pay for their orders?', 'field': 'payment_method', 'priority': 5,
    })
    assert added.status_code == 201
    reply = 'Customers will hand the courier cash when the flowers arrive. We used Razorpay on our old site.'
    monkeypatch.setattr(ai, 'is_configured', lambda: True)
    monkeypatch.setattr(ai, 'extract_requirements', lambda *args, **kwargs: [
        {'title': 'Cash on delivery', 'field': 'order_payment_method', 'value': 'Cash on delivery',
         'quote': 'Customers will hand the courier cash when the flowers arrive.'},
        {'title': 'Old website', 'field': 'feature', 'quote': 'We used Razorpay on our old site.'},
    ])
    monkeypatch.setattr(ai, 'review_questions', lambda *args, **kwargs: {'reviews': []})
    response = client.post(f"/api/projects/{project['id']}/responses", json={'text': reply})
    assert response.status_code == 201
    updated = response.json()['project']
    payment = next(q for q in updated['questions'] if q['id'] == added.json()['id'])
    assert payment['status'] == 'answered' and payment['answer'] == 'Cash on delivery'
    assert not updated['scope_changes']
