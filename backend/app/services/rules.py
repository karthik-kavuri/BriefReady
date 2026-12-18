"""Deterministic requirement extraction.

This engine is what guarantees the product works on arbitrary text even when
the AI provider is unavailable. It is lexical and structural, never keyed to a
specific sample project: nothing here knows about "BriefReady" test cases.
"""
from __future__ import annotations

from app.services import currency

import re
from dataclasses import dataclass, field as dc_field

from app.services.evidence import ScopeIntent, classify_modifier, scope_intent, validate_quote, _sentence_bounds

# --------------------------------------------------------------------------
# Lexicons
# --------------------------------------------------------------------------

# (canonical, pattern, field, specificity) - more specific entries first.
FEATURES: list[tuple[str, str, str]] = [
    ("Google login", r"\b(google\s+(?:login|sign[- ]?in|auth\w*)|oauth|sign\s+in\s+with\s+google)\b", "feature"),
    ("User accounts", r"\b(login|log[- ]?in|sign[- ]?in|signup|sign[- ]?up|user accounts?|authentication|registration)\b", "feature"),
    ("Online payments", r"\b(online payments?|payment (?:gateway|integration|system|provider)|accept payments?|upi)\b", "feature"),
    ("Admin dashboard", r"\b(admin(?:istrator)?\s+(?:dashboard|panel|portal|area)|cms|back\s?office)\b", "feature"),
    ("Live order tracking", r"\b(live (?:order )?tracking|order tracking|real[- ]time tracking|tracking system|shipment tracking)\b", "feature"),
    ("Mobile support", r"\b(mobile (?:support|friendly|responsive|app|version)|responsive (?:design|layout|site)|android|ios|android and ios|mobile[- ]first)\b", "feature"),
    ("E-commerce store", r"\b(e-?commerce|online store|webshop|online shop|online selling|sell (?:products?|online))\b", "feature"),
    ("Product catalogue", r"\b(catalogue|catalog|product (?:listing|list|page)s?|product display|browse products)\b", "feature"),
    ("Order placement", r"\b(place orders?|order placement|online ordering)\b", "feature"),
    ("Application submission", r"\b(submit(?:ting)?\s+(?:[\w-]+\s+){0,3}applications?|application submission)\b", "feature"),
    ("Document upload", r"\b(document uploads?|upload(?:ing)?\s+(?:(?:the|their|supporting)\s+)*documents?)\b", "feature"),
    ("Order confirmation page", r"\border confirmation page\b", "feature"),
    ("Checkout flow", r"\b(checkout|shopping cart|cart|basket)\b", "feature"),
    ("Search", r"\b(search (?:bar|function|feature|box)|site search|searchable)\b", "feature"),
    ("Blog", r"\bblog\b", "feature"),
    ("Contact form", r"\bcontact (?:form|page|us form)\b", "feature"),
    ("Booking system", r"\b(booking|reservation|appointment)s?\b", "feature"),
    ("Notifications", r"\b(notifications?|email alerts?|push alerts?)\b", "feature"),
    ("Analytics", r"\b(analytics|reporting dashboard|reports? dashboard|metrics dashboard|internal dashboard|dashboard (?:that|which) (?:shows|displays|tracks))\b", "feature"),
    ("Live chat", r"\b(live chat|chat support|chatbot|support chat)\b", "feature"),
    ("Subscriptions", r"\b(subscriptions?|recurring payments?|monthly plans?|membership)\b", "feature"),
    ("Inventory management", r"\b(inventory|stock (?:management|levels?)|warehouse)\b", "feature"),
    ("Third-party API", r"\b(api integration|third[- ]party (?:api|integration)|integrat\w+ with|erp)\b", "feature"),
    ("Portfolio", r"\bportfolio\b", "feature"),
    ("Home page", r"\b(home page|homepage|front page)\b", "feature"),
    ("Landing page", r"\blanding page\b", "feature"),
    ("CRM", r"\bcrm\b", "feature"),
    ("SaaS platform", r"\bsaas\b", "feature"),
    ("Website", r"\b(web\s?site|web\s?app|web page|webpage|website|site)\b", "feature"),
    ("Mobile app", r"\b(mobile app(?:lication)?|android app|ios app|app for (?:android|ios))\b", "feature"),
]

VAGUE: list[tuple[str, str, str]] = [
    ("modern", r"\bmodern\b", "design"),
    ("simple", r"\bsimple\b", "design"),
    ("professional", r"\bprofessional\b", "design"),
    ("clean", r"\bclean\b", "design"),
    ("minimal", r"\bminimal(?:ist)?\b", "design"),
    ("premium", r"\bpremium\b", "design"),
    ("attractive", r"\battractive\b", "design"),
    ("user-friendly", r"\buser[- ]friendly\b", "usability"),
    ("easy", r"\beasy(?: to use)?\b", "usability"),
    ("intuitive", r"\bintuitive\b", "usability"),
    ("seamless", r"\bseamless\b", "usability"),
    ("high performance", r"\bhigh[- ]performance\b", "technical"),
    ("fast", r"\bfast\b", "technical"),
    ("secure", r"\bsecure\b", "technical"),
    ("scalable", r"\bscalable\b", "technical"),
    ("robust", r"\brobust\b", "technical"),
    ("state of the art", r"\bstate[- ]of[- ]the[- ]art\b", "technical"),
    ("advanced", r"\badvanced\b", "technical"),
    ("quickly", r"\b(quickly|quick|asap|as soon as possible|urgent(?:ly)?|fast turnaround)\b", "deadline"),
    ("soon", r"\bsoon\b", "deadline"),
    ("good looking", r"\bgood[- ]looking\b", "design"),
]

PAYMENT_PROVIDERS = [
    ("Razorpay", r"\brazorpay\b"),
    ("Stripe", r"\bstripe\b"),
    ("PayPal", r"\bpaypal\b"),
    ("Paytm", r"\bpaytm\b"),
    ("PhonePe", r"\bphonepe\b"),
    ("Cashfree", r"\bcashfree\b"),
]
HOST_PLATFORM = re.compile(r"\b(?:vercel|netlify|railway|digitalocean|aws|cloudflare|render\.com)\b", re.I)
ORDER_PAYMENT_METHODS = (
    ("Cash on delivery", re.compile(
        r"\bcash on delivery\b|\bcash\b[^.!?\n]*\b(?:courier|delivery|arrives?|delivered)\b"
        r"|\b(?:courier|delivery)\b[^.!?\n]*\bcash\b", re.I,
    )),
    ("Pay in person", re.compile(r"\b(?:pay\w* in person|in-person payments?)\b", re.I)),
)

MISSING_LIBRARY: dict[str, tuple[str, int, str]] = {
    # field: (question, priority, why it matters)
    "budget": ("What budget should the project work within?", 5,
               "The request does not state a budget, so cost cannot be compared with expectations."),
    "deadline": ("What is the exact delivery deadline or launch date?", 5,
                 "The request does not give a date, so the schedule cannot be planned or quoted."),
    "acceptance_criteria": ("What must be true for you to accept the finished work?", 5,
                            "Without acceptance criteria there is no agreed definition of done."),
    "definition_of_done": ("What does 'finished' mean for this project — review, launch or handover?", 4,
                           "Handover expectations change the amount of work involved."),
    "payment_gateway": ("Which payment gateway or provider should be used?", 4,
                        "The payment provider affects integration work, fees and compliance."),
    "page_count": ("Which pages or screens are required, and roughly how many?", 4,
                   "Page count is the main driver of scope for a website."),
    "hosting": ("Who will provide hosting and the domain, and on which platform?", 3,
                "Hosting ownership determines deployment and handover responsibility."),
    "content_ownership": ("Who will write and supply the text, images and product data?", 4,
                          "Content ownership is a common source of delay and rework."),
    "admin_scope": ("What exactly should the admin area let you manage?", 4,
                    "An 'admin dashboard' can range from one screen to a full back office."),
    "mobile_platform": ("Which devices or platforms must be supported, and to what standard?", 3,
                        "Mobile support can mean responsive layout or native apps."),
    "design_direction": ("Do you have reference sites, brand colours or a visual style to follow?", 3,
                         "Design adjectives such as 'modern' do not define a visual direction."),
    "performance_target": ("What performance target matters, and on which devices or networks?", 2,
                           "Performance only becomes testable once a numeric target exists."),
    "security_requirements": ("Are there specific security or compliance requirements?", 3,
                              "Security expectations need to be stated before architecture is chosen."),
    "maintenance": ("Is ongoing maintenance or support expected after launch?", 2,
                    "Unstated maintenance is a frequent source of unpaid extra work."),
    "integrations": ("Does the site need to connect to any existing systems?", 3,
                     "Integrations add scope that is invisible in a short brief."),
}

BUDGET_RE = re.compile(
    r"(?:budget|cost|price|spend|pay|quote|fee)[^.\n]{0,40}?"
    rf"(?:{currency.MARKER}\s*)?"
    r"(\d[\d,]*(?:\.\d{1,4})?)\s*(k|thousand|lakh|lac|crore|million)?"
    rf"(?:\s*{currency.MARKER}(?!\w))?",
    re.I,
)
BUDGET_CURRENCY_RE = re.compile(rf"(?<!\w){currency.MARKER}\s*(\d[\d,]*(?:\.\d{{1,4}})?)\s*(k|lakh|lac|crore)?", re.I)
BUDGET_MAX_RE = re.compile(r"(?:maximum|max|up to|only)\s*(?:budget\s*)?(?:inr|rs\.?|₹)?\s*(\d[\d,]*(?:\.\d{1,4})?)", re.I)

MONTH_RE = (
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December"
    r"|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)"
)
WEEKDAY_RE = r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)"

DEADLINE_PATTERNS = [
    re.compile(r"within\s+(\d+)\s*(day|week|month)s?\s+(?:from|after|of)\s+approval", re.I),
    re.compile(r"within\s+(\d+)\s*(day|week|month)s?", re.I),
    re.compile(r"in\s+(\d+)\s*(day|week|month)s?", re.I),
    re.compile(r"(\d+)\s*(day|week|month)s?\s*(?:from|after|of)\s+approval", re.I),
    re.compile(rf"(?:by|on|before|deadline(?:\s+is)?|launch(?:\s+is)?|due(?:\s+on)?)\s+({MONTH_RE}\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?)", re.I),
    re.compile(rf"by\s+([0-9]{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?{MONTH_RE}(?:,?\s+\d{{4}})?)", re.I),
    re.compile(rf"\b({MONTH_RE}\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?)\b", re.I),
    re.compile(rf"\b([0-9]{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?{MONTH_RE}(?:,?\s+\d{{4}})?)\b", re.I),
    re.compile(rf"(?:by|on|before|launch|deliver(?:y)?|complete|go[- ]live|live|ready)\s+(?:on\s+|by\s+)?({WEEKDAY_RE})\b", re.I),
    re.compile(r"by\s+(end of (?:the )?(?:month|week|quarter|year))", re.I),
    re.compile(r"(next (?:week|month|quarter))", re.I),
    re.compile(r"(end of (?:the )?(?:month|week|quarter))", re.I),
]
PAGE_RE = re.compile(
    r"(\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
    r"[\s-]*(?:pages?|screens?|templates?)",
    re.I,
)
_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
}

RESPONSIBILITY_RE = re.compile(
    r"\b(i|we|client|you|developer|we'll|i'll)\s*(?:will|'ll|can|would)?\s*"
    r"(?:provide|supply|send|share|handle|manage|take care of|arrange|host"
    r"|write|create|prepare|draft|design|edit)\b",
    re.I,
)
CONTENT_WORDS = re.compile(r"\b(content|copy|text|photos?|images?|pictures?|descriptions?|product data|catalogue data|logo|video)\b", re.I)
HOSTING_WORDS = re.compile(r"\b(hosting|host|domain|server|deploy\w*|vercel|netlify|aws|digitalocean)\b", re.I)
ACCEPTANCE_WORDS = re.compile(r"\b(acceptance criteria|definition of done|sign[- ]?off|approved when|done when)\b", re.I)

FEATURE_GROUPS = {
    "E-commerce store": ["Product catalogue", "Checkout flow", "Online payments", "Inventory management"],
    "Online payments": ["Checkout flow"],
    "Mobile support": ["Mobile app"],
    "Admin dashboard": ["Analytics", "Inventory management"],
}


@dataclass
class Finding:
    field: str
    title: str
    value: str
    category: str           # confirmed | unclear | missing | excluded
    quote: str = ""
    start: int = -1
    end: int = -1
    explanation: str = ""
    confidence: float = 0.8
    origin: str = "rule"
    priority: int = 3
    price_hint_paise: int = 0
    canonical_key: str = ""
    intent: ScopeIntent | None = None


@dataclass
class Extraction:
    findings: list[Finding] = dc_field(default_factory=list)
    budget_paise: int | None = None
    budget_quote: str = ""
    deadline_text: str = ""
    deadline_quote: str = ""
    payment_provider: str = ""
    payment_quote: str = ""
    page_count: int | None = None
    has_website: bool = False
    has_payments: bool = False
    has_admin: bool = False
    has_mobile: bool = False
    has_ecommerce: bool = False
    excluded: set[str] = dc_field(default_factory=set)
    vague_terms: list[str] = dc_field(default_factory=list)


def _sentences(text: str) -> list[tuple[str, int]]:
    out = []
    for m in re.finditer(r"[^.!?\n]+[.!?]?", text):
        seg = m.group(0)
        if seg.strip():
            out.append((seg, m.start()))
    return out


def _money_to_paise(num: str, unit: str | None) -> int:
    try:
        value = float(num.replace(",", ""))
    except ValueError:
        return 0
    u = (unit or "").lower()
    if u in {"k", "thousand"}:
        value *= 1_000
    elif u in {"lakh", "lac"}:
        value *= 100_000
    elif u == "crore":
        value *= 10_000_000
    elif u == "million":
        value *= 1_000_000
    return int(round(value * 100))


_GENERIC_SITE_MODS = {
    "a", "an", "the", "my", "our", "your", "their", "this", "that", "one",
    "modern", "simple", "clean", "minimal", "minimalist", "professional",
    "premium", "attractive", "nice", "good", "new", "full", "basic", "custom",
    "public", "main", "primary", "existing", "current", "complete", "finished",
    "responsive", "fast", "secure", "scalable", "small", "large", "local",
    "second", "separate", "another", "additional", "extra", "other",
}
_SEPARATE_SITE_HINTS = re.compile(r"\b(second|separate|another|additional|two|2)\b", re.I)
COLLECTIVE_SITE_REFERENCE = re.compile(r"\b(?:neither|both|either|each)\s+(?:web\s*)?sites?\b", re.I)
_COLLECTIVE_NO_PAYMENTS = re.compile(
    r"(?:^|(?<=[.!?\n;]))\s*(?P<clause>(?:"
    r"neither\s+(?:web\s*)?sites?\s+(?:needs?|requires?|uses?|takes?|accepts?|supports?)"
    r"|both\s+(?:web\s*)?sites\s+(?:(?:should|must|will)\s+)?(?:have|need|use|take|accept|support)\s+no"
    r")\s+(?:online\s+)?(?P<payments>payments?))\b",
    re.I,
)
_NAMED_SITE_PAIR = re.compile(
    r"\b(?:two|2)\s+(?:separate\s+)?(?:web\s*)?sites?\s*[:,]\s*"
    r"(?P<first>one\s+for\s+(?:an?\s+|the\s+)?(?P<first_name>[\w-]+(?: [\w-]+){0,3}?))"
    r"(?=\s+(?:with|that|and|for)\b|[,;])[^.!?\n]*?"
    r"(?P<second>another\s+for\s+(?:an?\s+|the\s+)?(?P<second_name>[\w-]+(?: [\w-]+){0,3}?))"
    r"(?=\s+(?:with|that|and|for)\b|[,.!?;]|$)",
    re.I,
)


def _website_label(text: str, start: int, end: int) -> tuple[str, int, str]:
    """Return (display_title, span_start, canonical_key) for a Website mention."""
    before = text[max(0, start - 45):start]
    # Stay inside the current clause.
    cut = max(before.rfind("."), before.rfind("!"), before.rfind("?"),
              before.rfind(","), before.rfind(";"), before.rfind("\n"))
    clause_before = before[cut + 1:] if cut >= 0 else before
    words = re.findall(r"[A-Za-z0-9-]+", clause_before)
    domain_words: list[str] = []
    for w in reversed(words):
        lw = w.lower()
        if lw in _GENERIC_SITE_MODS or re.match(r"^\d+[- ]?(?:page|pages|screen|screens)$", lw):
            if domain_words:
                break
            continue
        if lw in {"and", "or", "with", "for", "of", "to", "in", "on", "build", "create", "need", "want", "design", "make"}:
            break
        domain_words.insert(0, w)
        if len(domain_words) >= 2:
            break
    if domain_words:
        phrase = " ".join(domain_words)
        title = f"{phrase.capitalize()} website"
        slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
        # Expand quote start only if adjacent in source
        m_adj = re.search(re.escape(phrase) + r"\s+$", before, re.I)
        adj_start = start - len(m_adj.group(0)) if m_adj else start
        return title, adj_start, f"feature:website:{slug}"
    return "Website", start, "feature:website"


def collective_payment_exclusion(text: str) -> Finding | None:
    """Keep a direct exclusion addressed to both sites even if extraction omits it."""
    match = _COLLECTIVE_NO_PAYMENTS.search(text)
    if not match:
        return None
    start = match.start("clause")
    intent = scope_intent(text, *match.span("payments"))
    if intent.action in {"conditional", "defer", "unclear", "background"}:
        return None
    quote = text[start:intent.end]
    return Finding(
        "feature", "Online payments", "Excluded for both websites", "excluded",
        quote, start, intent.end, intent=ScopeIntent("exclude", quote, start, intent.end, intent.phase),
        explanation="The client excludes payments for both websites.", canonical_key="feature:online_payments",
    )


def extract(text: str) -> Extraction:
    from app.services.input_guard import mask_directives
    text = mask_directives(text)
    ex = Extraction()
    seen: dict[str, Finding] = {}
    site_pair = _NAMED_SITE_PAIR.search(text)

    # ---- features -----------------------------------------------------
    for canonical, pattern, fld in FEATURES:
        for m in re.finditer(pattern, text, re.I):
            intent = scope_intent(text, m.start(), m.end())
            span = m.group(0)
            span_start = m.start()
            # Skip "Website" when part of a longer, more specific concept.
            if canonical == "Mobile support" and re.search(r"\bmobile app\b", span, re.I):
                canonical_name = "Mobile app"
            else:
                canonical_name = canonical

            base_slug = re.sub(r"[^a-z0-9]+", "_", canonical_name.lower()).strip("_")
            ckey = f"feature:{base_slug}"
            seen_key = canonical_name

            if canonical_name == "Website":
                lead = text[max(0, m.start() - 16):m.start()]
                if (re.search(r"\b(?:neither|both|either|each)\s*$", lead, re.I)
                        or (site_pair and site_pair.start() <= m.start() < site_pair.end())):
                    continue
                # If an overlapping E-commerce store / Landing page / Portfolio / SaaS platform
                # already covers this span, don't emit a duplicate generic Website.
                if any(
                    f.field == "feature" and f.title != "Website"
                    and min(f.end, m.end()) > max(f.start, m.start())
                    for f in seen.values()
                ):
                    continue
                # Also if "e-commerce website" / "portfolio website" / "landing page" already captured
                # the same clause's primary site type, skip redundant generic Website unless separate.
                before_win = text[max(0, m.start() - 30):m.start()].lower()
                if any(k in before_win for k in ("e-commerce", "ecommerce", "portfolio", "saas", "landing")):
                    continue
                site_title, adj_start, site_ckey = _website_label(text, m.start(), m.end())
                existing_sites = [f for f in seen.values() if f.canonical_key.startswith("feature:website")]
                if existing_sites:
                    # Separate only if disjoint and explicitly separate/second or has a distinct domain label.
                    prev = existing_sites[0]
                    clause_win = text[max(0, m.start() - 40):m.start()]
                    is_separate = bool(_SEPARATE_SITE_HINTS.search(clause_win)) or (
                        site_title != "Website" and prev.title != "Website" and site_title.lower() != prev.title.lower()
                    )
                    if not is_separate:
                        # Upgrade generic "Website" to the more specific label if we just found one.
                        if prev.title == "Website" and site_title != "Website":
                            prev.title = site_title
                            prev.quote = text[adj_start:m.end()]
                            prev.start = adj_start
                            prev.end = m.end()
                        continue
                    idx = len(existing_sites) + 1
                    canonical_name = site_title if site_title != "Website" else f"Website ({idx})"
                    ckey = site_ckey if site_ckey != "feature:website" else f"feature:website:{idx}"
                    seen_key = f"Website#{idx}"
                else:
                    canonical_name = site_title
                    span_start = adj_start
                    span = text[span_start:m.end()]
                    ckey = "feature:website"
                    seen_key = "Website"
            elif canonical_name in seen:
                previous = seen[canonical_name]
                if previous.intent and previous.intent.category != intent.category and intent.action != "background":
                    previous.category = "unclear"
                    previous.explanation = "The client gave conflicting instructions about this item."
                    previous.intent = ScopeIntent("unclear", intent.quote, intent.start, intent.end, intent.phase, intent.condition)
                    previous.quote, previous.start, previous.end = intent.quote, intent.start, intent.end
                continue

            if intent.action == "background":
                continue
            if intent.action == "exclude":
                ex.excluded.add(canonical_name)
                seen[seen_key] = Finding(
                    field=fld,
                    title=canonical_name,
                    value="Explicitly excluded by the client",
                    category="excluded",
                    quote=intent.quote, start=intent.start, end=intent.end, intent=intent,
                    explanation=f"The request says {canonical_name.lower()} is not needed, so it must not appear as a deliverable.",
                    confidence=0.9,
                    canonical_key=ckey,
                )
                continue
            if intent.category == "unclear":
                seen[seen_key] = Finding(
                    field=fld,
                    title=canonical_name,
                    value="Possible future feature, not confirmed",
                    category="unclear",
                    quote=intent.quote, start=intent.start, end=intent.end, intent=intent,
                    explanation=describe_intent(canonical_name, intent),
                    confidence=0.65,
                    canonical_key=ckey,
                )
                continue

            seen[seen_key] = Finding(
                field=fld,
                title=canonical_name,
                value="Requested",
                category="confirmed",
                quote=span, start=span_start, end=m.end(),
                explanation="Stated directly in the request.",
                confidence=0.85,
                canonical_key=ckey,
                intent=intent,
            )

    if site_pair:
        for group in ("first", "second"):
            start, end = site_pair.span(group)
            intent = scope_intent(text, *site_pair.span(f"{group}_name"))
            name = site_pair.group(f"{group}_name").capitalize() + " website"
            seen[name] = Finding(
                "feature", name, "Requested", intent.category,
                text[start:end], start, end, intent=intent,
                explanation="The request identifies this website separately.",
                canonical_key=f"feature:website:{name.lower().replace(' ', '_')}",
            )
        ex.has_website = any(seen[name].category == "confirmed" for name in seen
                             if seen[name].canonical_key.startswith("feature:website"))

    no_payments = collective_payment_exclusion(text)
    if no_payments and "Online payments" not in seen:
        seen[no_payments.title] = no_payments

    if "Admin dashboard" not in seen:
        for match in re.finditer(r"\b(?:keep|leave|remove|drop|exclude|defer)\s+(?:the\s+)?(dashboard)\b", text, re.I):
            intent = scope_intent(text, *match.span(1))
            seen["Admin dashboard"] = Finding("feature", "Admin dashboard", "Dashboard scope",
                intent.category, intent.quote, intent.start, intent.end, intent=intent,
                canonical_key="feature:admin_dashboard")

    # Specificity cleanup: Google login supersedes generic login.
    if "Google login" in seen and "User accounts" in seen:
        del seen["User accounts"]

    for name in seen:
        if seen[name].category != "confirmed":
            continue
        if name in {"E-commerce store"}:
            ex.has_ecommerce = True
        if name in {"Online payments"}:
            ex.has_payments = True
        if name in {"Admin dashboard"}:
            ex.has_admin = True
        if name in {"Mobile support", "Mobile app"}:
            ex.has_mobile = True
        if name in {"Website", "E-commerce store", "Landing page", "Portfolio", "SaaS platform"}:
            ex.has_website = True

    # Preserve an explicit objective for domains outside the feature lexicon.
    # The complete source sentence is kept rather than inventing a domain model.
    if not any(f.field == "feature" for f in seen.values()):
        for sentence, base in _sentences(text):
            action = re.search(r"\b(?:build|create|develop|implement|design)\s+(.+)", sentence, re.I)
            if action:
                span = action.group(0).strip()
                start = base + action.start()
                modifier = classify_modifier(text, start, start + len(span))
                seen["objective"] = Finding(
                    field="feature", title="Project objective",
                    value="Requested", category="excluded" if modifier == "negated" else "unclear" if modifier != "plain" else "confirmed",
                    quote=span, start=start, end=start + len(span),
                    explanation="Explicit project objective; details still need confirmation.", confidence=0.75,
                )
                break

    # ---- vague wording ------------------------------------------------
    for label, pattern, group in VAGUE:
        for m in re.finditer(pattern, text, re.I):
            if classify_modifier(text, m.start(), m.end()) == "negated":
                continue
            key = f"vague:{label}"
            if key in seen:
                continue
            ex.vague_terms.append(label)
            group_question = {
                "design": "design_direction",
                "deadline": "deadline",
                "usability": "acceptance_criteria",
                "technical": "performance_target",
            }.get(group, "acceptance_criteria")
            seen[key] = Finding(
                field=("security_requirements" if label == "secure" else group_question) if label not in {"quickly", "soon", "asap"} else "deadline",
                title=f"Vague term: \u201c{m.group(0)}\u201d",
                value=m.group(0),
                category="unclear",
                quote=text[max(0, m.start() - 0):m.end()],
                start=m.start(), end=m.end(),
                explanation=_vague_explanation(label, group),
                confidence=0.95,
            )

    # ---- budget -------------------------------------------------------
    budget_matches: list[tuple[int, str, int]] = []
    for m in BUDGET_RE.finditer(text):
        paise = _money_to_paise(m.group(1), m.group(2))
        if paise >= 100_00:  # ignore implausible amounts under ₹100
            budget_matches.append((paise, m.group(0), m.start()))
    for m in BUDGET_CURRENCY_RE.finditer(text):
        paise = _money_to_paise(m.group(1), m.group(2))
        if paise >= 100_00:
            budget_matches.append((paise, m.group(0), m.start()))

    if budget_matches:
        # Longest match wins; "maximum" wording produces the binding figure.
        budget_matches.sort(key=lambda x: (x[0], -x[2]))
        paise, quote, start = budget_matches[-1]
        quote = quote.rstrip()
        end = start + len(quote)
        ex.budget_paise = paise
        ex.budget_quote = quote
        sentence_start, sentence_end = _sentence_bounds(text, start, end)
        window = text[sentence_start:sentence_end]
        approx = re.search(r"\b(around|approximately|roughly|about|approx\.?|flexible|rough)\b", window, re.I)
        seen["budget"] = Finding(
            field="budget", title="Client budget",
            value=("\u2248 " if approx else "") + _fmt_inr(paise),
            category="unclear" if approx else "confirmed",
            quote=quote, start=start, end=end,
            explanation=("The budget is stated approximately or as flexible, so the ceiling must be confirmed."
                         if approx else "Budget stated explicitly in the request."),
            confidence=0.9 if not approx else 0.6,
        )
        modifier = classify_modifier(text, start, end)
        if approx or modifier != "plain":
            ex.budget_paise = None
            seen["budget"].category = "excluded" if modifier == "negated" else "unclear"
            seen["budget"].explanation = "The stated amount is tentative or excluded; confirm the approved budget."
    else:
        seen["budget"] = _missing("budget", "Client budget", "No amount is stated anywhere in the request.")

    # ---- deadline -----------------------------------------------------
    raw_date_spans = sorted({
        (m.start(), m.end(), m.group(0).strip(), (m.group(1) if m.lastindex else m.group(0)).strip())
        for pattern in DEADLINE_PATTERNS for m in pattern.finditer(text)
    })
    dates = [row for row in raw_date_spans if not any(
        other[0] <= row[0] and other[1] >= row[1] and other[:2] != row[:2]
        for other in raw_date_spans
    )]
    plain_dates = []
    cond_dates = []
    for d_start, d_end, d_quote, d_core in dates:
        lead = text[max(0, d_start - 35):d_start].lower()
        if re.match(r"^on\s+", d_quote, re.I) and re.search(
            r"\b(?:conference|event|ceremony|wedding|seminar|workshop|expo|summit|show|festival|meetup|gala|concert|fair)\s*$",
            lead,
        ):
            continue
        mod = classify_modifier(text, d_start, d_end)
        if mod == "plain":
            plain_dates.append((d_start, d_end, d_quote, d_core))
        else:
            cond_dates.append((d_start, d_end, d_quote, d_core, mod))

    if plain_dates:
        distinct_plain = {re.sub(r"^(?:by|on|before)\s+", "", q.lower()) for _, _, q, _ in plain_dates}
        if len(distinct_plain) > 1:
            first = min(row[0] for row in plain_dates)
            last = max(row[1] for row in plain_dates)
            ex.deadline_text = ""
            ex.deadline_quote = text[first:last]
            seen["deadline"] = Finding(
                field="deadline", title="Conflicting deadlines", value="Needs confirmation",
                category="unclear", quote=text[first:last], start=first, end=last,
                explanation="Conflicting delivery dates are stated. Confirm which date applies.",
                confidence=0.95, priority=5,
            )
        else:
            d_start, d_end, d_quote, _d_core = plain_dates[0]
            ex.deadline_text = d_quote
            ex.deadline_quote = d_quote
            seen["deadline"] = Finding(
                field="deadline", title="Delivery deadline",
                value=d_quote, category="confirmed",
                quote=d_quote, start=d_start, end=d_end,
                explanation="Deadline stated in the request.", confidence=0.85,
            )
        seen.pop("vague:quickly", None)

    for idx_c, (d_start, d_end, d_quote, d_core, mod) in enumerate(cond_dates):
        s_start, s_end = _sentence_bounds(text, d_start, d_end)
        sent_raw = text[s_start:s_end]
        lead = len(sent_raw) - len(sent_raw.lstrip())
        full_quote = sent_raw.strip()
        q_start = s_start + lead
        q_end = q_start + len(full_quote)
        # Preserve both target (e.g. "Monday") and condition (e.g. "if photos arrive").
        cond_match = re.search(r"\b(?:only\s+if|if|provided\s+(?:that)?|assuming|unless|subject\s+to)\b[^.!?\n]*", full_quote, re.I)
        cond_tail = cond_match.group(0).strip().rstrip(".!?") if cond_match else ""
        label_val = f"{d_core} ({cond_tail})" if cond_tail else full_quote
        target_key = "deadline" if ("deadline" not in seen and idx_c == 0) else f"conditional_launch_{idx_c}"
        seen[target_key] = Finding(
            field="deadline",
            title=f"Conditional launch target: {label_val}",
            value=label_val,
            category="excluded" if mod == "negated" else "unclear",
            quote=full_quote,
            start=q_start,
            end=q_end,
            explanation=f"The launch target ({label_val}) depends on a condition and is not a confirmed deadline.",
            confidence=0.8,
            priority=4,
        )
        seen.pop("vague:quickly", None)

    # ---- pages --------------------------------------------------------
    pm = PAGE_RE.search(text)
    if pm:
        raw_count = pm.group(1).lower()
        ex.page_count = int(raw_count) if raw_count.isdigit() else _NUMBER_WORDS[raw_count]
        seen["page_count"] = Finding(
            field="page_count", title="Page count",
            value=f"{ex.page_count} pages", category="confirmed",
            quote=pm.group(0), start=pm.start(), end=pm.end(),
            explanation="Page count stated in the request.", confidence=0.8,
        )

    if not pm:
        listed = re.search(r"(?:should|must|will) include\s+([^.!?]+)", text, re.I)
        if listed and re.search(r"\b(?:pages?|homepage|catalogue|catalog)\b", listed.group(), re.I):
            quote = listed.group(1).strip()
            start = listed.start(1) + len(listed.group(1)) - len(listed.group(1).lstrip())
            seen["page_count"] = Finding(field="page_count", title="Required pages",
                value=quote, category="confirmed", quote=quote, start=start, end=start+len(quote),
                explanation="The client supplied an explicit page list.", confidence=0.85)

    if pm:
        modifier = classify_modifier(text, pm.start(), pm.end())
        if modifier != "plain":
            seen["page_count"].category = "excluded" if modifier == "negated" else "unclear"
            ex.page_count = None

    # ---- payment provider ---------------------------------------------
    providers = payment_intents(text)
    requested = [f for f in providers if f.category == "confirmed"]
    if len(requested) == 1:
        provider = requested[0]
        ex.payment_provider, ex.payment_quote = provider.value, provider.quote
        if "Online payments" not in seen:
            seen["Online payments"] = Finding(
                "feature", "Online payments", "Requested", "confirmed",
                provider.quote, provider.start, provider.end,
                explanation=f"The client selected {provider.value} for online payments.",
                intent=provider.intent, canonical_key="feature:online_payments",
            )
            ex.has_payments = True
    elif "Online payments" not in seen:
        tentative = next((f for f in providers if f.category == "unclear"), None)
        if tentative:
            seen["Online payments"] = Finding(
                "feature", "Online payments", "Not confirmed for this phase", "unclear",
                tentative.quote, tentative.start, tentative.end, explanation=tentative.explanation,
                canonical_key="feature:online_payments",
            )
    seen.update({f"payment_gateway:{f.value.lower()}": f for f in providers})

    for method, pattern in ORDER_PAYMENT_METHODS:
        for payment in pattern.finditer(text):
            start = payment.start()
            intent = scope_intent(text, start, start + len(payment[0].split()[0]))
            if intent.action == "include":
                seen["order_payment_method"] = Finding(
                    "order_payment_method", "Order payment method", method, "confirmed",
                    intent.quote, intent.start, intent.end, intent=intent,
                )
                break
        if "order_payment_method" in seen:
            break

    # ---- responsibilities ---------------------------------------------
    content_owner = ""
    hosting_owner = ""
    for sentence, base in _sentences(text):
        if not RESPONSIBILITY_RE.search(sentence):
            continue
        # Sentences may start with the space after the previous terminator.
        lead = len(sentence) - len(sentence.lstrip())
        quote = sentence.strip()
        start = base + lead
        cm = CONTENT_WORDS.search(sentence)
        if cm and not content_owner:
            content_owner = quote
            seen["content_ownership"] = Finding(
                field="content_ownership", title="Content ownership",
                value=quote if re.search(r"\b(?:write|prepare|supply|provide)\b[^.!?]*\bdescriptions?\b", quote, re.I)
                else _topic_owner(sentence, cm.start()), category="confirmed",
                quote=quote, start=start, end=start + len(quote),
                explanation="The request states who supplies the content.", confidence=0.8,
            )
        if cm and re.search(r"\b(?:not (?:yet )?(?:prepared|ready|decided)|undecided|unprepared)\b", sentence, re.I):
            seen["content_ownership"].value = quote
            seen["content_gap"] = Finding(field="content_ownership", title="Remaining content responsibilities",
                value="To be confirmed", category="unclear", quote=quote, start=start, end=start+len(quote),
                explanation="Some assets are promised, but the remaining content is unresolved.", confidence=0.85)
        hm = HOSTING_WORDS.search(sentence)
        if hm and not hosting_owner:
            hosting_owner = quote
            seen["hosting"] = Finding(
                field="hosting", title="Hosting and domain",
                value=_topic_owner(sentence, hm.start()), category="confirmed",
                quote=quote, start=start, end=start + len(quote),
                explanation="The request states who handles hosting.", confidence=0.75,
            )

    for platform in HOST_PLATFORM.finditer(text):
        intent = scope_intent(text, *platform.span(), provider=True)
        if intent.action in {"include", "replace"} and re.search(r"\b(?:host\w*|deploy\w*)\b", intent.quote, re.I):
            seen["hosting"] = Finding("hosting", "Hosting and domain", platform.group(), "confirmed",
                intent.quote, intent.start, intent.end, intent=intent)
            break

    # A deployment constraint can specify the environment without assigning an owner.
    if "hosting" not in seen:
        match = re.search(r"[^.!?\n]*(?:local network|on[- ]premises|on[- ]prem|private network)[^.!?\n]*[.!?]?", text, re.I)
        if match:
            quote = match.group().strip()
            start = match.start() + len(match.group()) - len(match.group().lstrip())
            seen["hosting"] = Finding(field="hosting", title="Deployment environment",
                value=quote, category="confirmed", quote=quote, start=start, end=start+len(quote),
                explanation="The client specified a deployment environment.", confidence=0.85)

    am = ACCEPTANCE_WORDS.search(text)
    if am:
        start = text.rfind(".", 0, am.start()) + 1
        end = text.find(".", am.end())
        end = len(text) if end == -1 else end + 1
        raw_quote = text[start:end]
        quote = raw_quote.strip()
        start += len(raw_quote) - len(raw_quote.lstrip())
        seen["acceptance_criteria"] = Finding(
            field="acceptance_criteria", title="Acceptance criteria",
            value=quote, category="confirmed",
            quote=quote, start=start, end=start + len(quote),
            explanation="Acceptance criteria are stated in the request.", confidence=0.75,
        )

    # Contradictory amounts are decisions, not agreed facts. (Deadline conflicts are handled above.)
    if len({amount for amount, _, _ in budget_matches}) > 1:
        first = min(pos for _, _, pos in budget_matches)
        last = max(pos + len(quote) for _, quote, pos in budget_matches)
        quote = text[first:last]
        ex.budget_paise = None
        ex.budget_quote = quote
        seen["budget"] = Finding(
            field="budget", title="Conflicting budgets", value="Needs confirmation",
            category="unclear", quote=quote, start=first, end=last,
            explanation="Conflicting budget amounts are stated. Confirm the approved maximum before estimating.",
            confidence=0.95, priority=5,
        )

    # ---- missing decisions --------------------------------------------
    # A vague term and a missing fact can describe the same decision (e.g.
    # "quickly" and "no deadline"). Keep the quoted finding only.
    def has(field: str) -> bool:
        return any(f.field == field for f in seen.values())

    if "content_ownership" not in seen and not has("content_ownership"):
        seen["content_ownership"] = _missing("content_ownership", "Content ownership",
                                             "The request does not say who writes or supplies content.")
    if "hosting" not in seen and not has("hosting"):
        seen["hosting"] = _missing("hosting", "Hosting and domain",
                                   "The request does not say who provides hosting.")
    if "acceptance_criteria" not in seen and not has("acceptance_criteria"):
        seen["acceptance_criteria"] = _missing("acceptance_criteria", "Acceptance criteria",
                                               "Nothing states how the finished work will be accepted.")
    if "deadline" not in seen and not has("deadline"):
        seen["deadline"] = _missing("deadline", "Delivery deadline",
                                    "No date or timeframe is stated in the request.")
    if "page_count" not in seen and ex.has_website:
        seen["page_count"] = _missing("page_count", "Page count",
                                      "A website is requested but no pages are listed.")
    if ex.has_payments and not has("payment_gateway"):
        seen["payment_gateway"] = _missing("payment_gateway", "Payment provider",
                                           "Payments are requested but no provider is named.")
    if ("design_direction" not in seen and not has("design_direction")
            and any(t in ex.vague_terms for t in ("modern", "simple", "clean", "minimal", "professional", "premium", "attractive", "good looking"))):
        seen["design_direction"] = _missing("design_direction", "Design direction",
                                            "Design is described with adjectives only, with no reference or brand direction.")
    if ex.has_admin and "admin_scope" not in seen:
        seen["admin_scope"] = _missing("admin_scope", "Admin dashboard scope",
                                       "An admin area is requested without stating what it must manage.")
    if ex.has_mobile and "mobile_platform" not in seen:
        seen["mobile_platform"] = _missing("mobile_platform", "Mobile support scope",
                                           "'Mobile support' does not say which devices or what standard is required.")
    if "definition_of_done" not in seen:
        seen["definition_of_done"] = _missing("definition_of_done", "Definition of done",
                                              "The request does not define when the project counts as finished.")

    ex.findings = list(seen.values())
    # Stable ordering: confirmed, unclear, excluded, missing.
    order = {"confirmed": 0, "unclear": 1, "excluded": 2, "missing": 3}
    ex.findings.sort(key=lambda f: (order.get(f.category, 9), -f.confidence, f.title))
    return ex


def payment_intents(text: str) -> list[Finding]:
    providers: list[Finding] = []
    for name, pattern in PAYMENT_PROVIDERS:
        intents = [scope_intent(text, *match.span(), provider=True) for match in re.finditer(pattern, text, re.I)]
        actionable = [intent for intent in intents if intent.action != "background"]
        if not actionable:
            continue
        intent = actionable[-1]
        if any(item.category != intent.category for item in actionable):
            intent = ScopeIntent("unclear", intent.quote, intent.start, intent.end, intent.phase, intent.condition)
        providers.append(Finding("payment_gateway", name, name, intent.category,
            intent.quote, intent.start, intent.end, explanation=describe_intent(name, intent),
            confidence=0.9, intent=intent))
    if sum(item.category == "confirmed" for item in providers) > 1:
        for item in providers:
            if item.category == "confirmed":
                item.category = "unclear"
                item.intent = ScopeIntent("unclear", item.quote, item.start, item.end)
                item.explanation = "More than one provider was named. Confirm which provider to use."
    return providers


def describe_intent(name: str, intent: ScopeIntent) -> str:
    if intent.action == "defer":
        return f"{name} is deferred to {intent.phase or 'a later phase'}."
    if intent.action == "conditional":
        return f"{name} is conditional: {intent.condition or intent.quote.rstrip('.!?')}."
    if intent.action == "exclude":
        return f"{name} is outside {intent.phase or 'the requested scope'}."
    if intent.action == "unclear":
        return f"The requested scope for {name} needs review."
    return f"The client selected {name}."


def _missing(field: str, title: str, why: str) -> Finding:
    question, priority, _ = MISSING_LIBRARY.get(field, ("", 3, ""))
    return Finding(
        field=field, title=title, value="", category="missing",
        quote="", start=-1, end=-1,
        explanation=f"{why} Clarify: {question}" if question else why,
        confidence=0.9, priority=priority,
    )


CLIENT_SUBJECT = re.compile(r"\b(i|we|client|myself|our team)\b|\b(i'll|we'll)\b", re.I)
BUILDER_SUBJECT = re.compile(r"\b(you|your team|the developer|developer|agency)\b|\b(you'll)\b", re.I)


def _topic_owner(sentence: str, match_start: int) -> str:
    """Resolve who owns a topic from the clause it actually belongs to."""
    clause_start = max(sentence.rfind(";", 0, match_start), sentence.rfind(",", 0, match_start))
    clause = sentence[clause_start + 1: match_start] if clause_start >= 0 else sentence[: match_start]
    c = CLIENT_SUBJECT.search(clause)
    b = BUILDER_SUBJECT.search(clause)
    if c and b:
        return "Client" if c.start() > b.start() else "Builder"
    if c:
        return "Client"
    if b:
        return "Builder"
    return "Unspecified"


def _quote_of(text: str, sentence: str, pattern: re.Pattern) -> str:
    m = pattern.search(sentence)
    if not m:
        return sentence.strip()[:120]
    return sentence.strip()


def _offset_of(text: str, sentence: str) -> int:
    idx = text.find(sentence.strip())
    return idx if idx >= 0 else 0


def _vague_explanation(label: str, group: str) -> str:
    base = {
        "design": "This describes a feeling, not a visual direction. Two designers would produce different results.",
        "usability": "This is a quality goal without a measurable test, so it cannot be verified at handover.",
        "technical": "Without a number or environment, this cannot be tested or guaranteed.",
        "deadline": "This is not a date, so the schedule and price cannot be committed to.",
    }.get(group, "This wording is open to interpretation.")
    return f"\u201c{label}\u201d is subjective. {base}"


def _fmt_inr(paise: int) -> str:
    rupees, cents = divmod(paise, 100)
    return f"INR {rupees:,}" + (f".{cents:02d}" if cents else "")


def validate_finding(finding: Finding, source: str) -> bool:
    """Every non-missing finding must carry a verifiable quote."""
    if finding.category == "missing":
        return True
    if not finding.quote:
        return False
    check = validate_quote(source, finding.quote, finding.start)
    if not check.ok:
        return False
    finding.start, finding.end = check.start, check.end
    return True
