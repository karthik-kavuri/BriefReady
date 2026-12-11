from app.services.evidence import classify_modifier, is_trivial, validate_quote


def test_exact_quote_offsets_are_recovered():
    src = "Build a modern website quickly."
    r = validate_quote(src, "modern website", 0)
    assert r.ok and src[r.start:r.end] == "modern website"


def test_fabricated_quote_is_rejected():
    assert not validate_quote("Build a modern website.", "a beautiful dashboard").ok


def test_whitespace_variant_still_matches():
    src = "Build a modern   website."
    r = validate_quote(src, "modern website")
    assert r.ok and src[r.start:r.end].startswith("modern")


def test_trivial_fragments_rejected():
    assert is_trivial("the") and is_trivial("it")
    assert not is_trivial("online payments")


def test_negation_detected():
    src = "We do not need Google login."
    i = src.index("Google")
    assert classify_modifier(src, i, src.index("login") + 5) == "negated"


def test_negation_not_confused_by_quantity():
    src = "No more than 5 pages are needed."
    i = src.index("pages")
    assert classify_modifier(src, i, i + 5) == "plain"


def test_bare_no_negates_a_noun_phrase():
    for src in (
        "No online payments.",
        "Build a shop with no online payments.",
        "I'll write the copy. No online payments.",
    ):
        i = src.index("online payments")
        assert classify_modifier(src, i, i + len("online payments")) == "negated"


def test_conditional_detected():
    src = "We might add payment integration later."
    i = src.index("payment")
    assert classify_modifier(src, i, i + 20) == "conditional"


def test_trailing_negation_detected():
    src = "The admin dashboard is not needed."
    i = src.index("admin")
    assert classify_modifier(src, i, i + 15) == "negated"


def test_full_sentence_quote_does_not_inherit_next_sentences_condition():
    source = "Certificates are required. We might add live chat later."
    quote = "Certificates are required."
    assert classify_modifier(source, 0, len(quote)) == "plain"
    start = source.index("live chat")
    assert classify_modifier(source, start, start + len("live chat")) == "conditional"


def test_full_sentence_quote_does_not_inherit_next_sentences_uncertainty():
    source = "Budget INR 40,000. Maybe we will launch later."
    assert classify_modifier(source, 0, len("Budget INR 40,000.")) == "plain"


def test_clause_level_conditional_expressions():
    cases = [
        ("We need a website. Add live chat if the budget permits.", "live chat", "conditional"),
        ("An admin dashboard would be nice if the budget permits.", "admin dashboard", "conditional"),
        ("Add a blog if possible.", "blog", "conditional"),
        ("Preferably add dark mode.", "dark mode", "conditional"),
        ("Customers can browse products, though we might add Razorpay later.", "browse products", "plain"),
        ("Customers can browse products, though we might add Razorpay later.", "Razorpay", "conditional"),
        ("Add live chat, if the budget permits.", "live chat", "conditional"),
    ]
    for src, span, expected in cases:
        idx = src.index(span)
        assert classify_modifier(src, idx, idx + len(span)) == expected, (src, span)


def test_semantic_support_rejects_unrelated_quote():
    from app.services.evidence import supports_claim

    assert not supports_claim("Facial recognition", "feature", "Requested", "Build a website for my bakery.")
    assert supports_claim("E-commerce store", "feature", "Requested", "Customers should be able to browse products and place orders.")
    assert supports_claim("Online payments", "feature", "Requested", "pay on the website")


def test_shared_generic_words_cannot_support_invented_capabilities():
    from app.services.evidence import supports_claim
    for title, quote in [
        ('Website facial recognition', 'Build a website for my bakery.'),
        ('Google login', 'Customers need login.'),
        ('Stripe payments', 'Customers can pay online.'),
        ('Shopping cart', 'Build an online store.'),
        ('Product inventory management', 'Customers browse products.'),
    ]:
        assert not supports_claim(title, 'feature', '', quote), (title, quote)
    assert supports_claim('Shopping basket', 'feature', '', 'Customers use a cart.')
    assert supports_claim('Product catalogue', 'feature', '', 'browse products in a catalog')
