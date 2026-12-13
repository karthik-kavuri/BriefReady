"""Validate AI interpretations and fall back to deterministic extraction on unavailability."""
from __future__ import annotations

import logging
import re

from app.services import ai, rules
from app.config import settings
from app.services.input_guard import mask_directives
from app.schemas import AIItem
from pydantic import ValidationError
from app.services.evidence import ScopeIntent, classify_modifier, scope_intent, supports_claim, validate_quote
from app.services.rules import Extraction, Finding

log = logging.getLogger("briefready.extraction")

SEVERITY = {"excluded": 0, "unclear": 1, "confirmed": 2}
VALID_FIELDS = {
    "feature", "budget", "deadline", "page_count", "payment_gateway", "hosting",
    "content_ownership", "acceptance_criteria", "definition_of_done", "design_direction",
    "performance_target", "security_requirements", "integrations", "admin_scope",
    "mobile_platform", "maintenance", "other",
    "order_payment_method", "scope_detail",
}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


SINGLE_FACTS = {"budget", "deadline", "page_count", "payment_gateway", "hosting", "content_ownership"}
REVIEWED_UNCLEAR = "ai_reviewed"
REJECTED_UNCLEAR = "ai_rejected"


def _is_website_title(title: str) -> bool:
    low = title.lower()
    return bool(re.search(r"\b(?:website|web site|site)\b", low)) and not bool(
        re.search(r"\b(?:e-?commerce|online store|landing page|portfolio|saas)\b", low)
    )


def _feature_key(title: str) -> str:
    if _norm(title) in {"product browsing", "browse products", "product catalog browsing", "product catalogue browsing"}:
        return "product catalogue"
    for canonical, pattern, _ in rules.FEATURES:
        match = re.search(pattern, title, re.I)
        if match:
            rest = set(_norm(title[:match.start()] + " " + title[match.end():]).split())
            descriptors = {"parent", "student", "patient", "table", "clinic", "photographer", "restaurant", "product",
                           "online", "client", "later", "no", "system", "appointment", "booking",
                           "website", "app", "portal",
                           "store", "flow", "feature", "processing", "integration", "functionality", "capability",
                           "required", "support", "supporting", "exclusion", "modern", "a", "an", "with", "without", "not",
                           "needed", "shopping", "browsing"}
            if rest <= descriptors:
                return _norm(canonical)
    words = [w[:-1] if w.endswith("s") and not w.endswith("ss") else w
             for w in _norm(title).split() if w not in {"feature", "functionality", "required", "no"}]
    return " ".join(words)


def canonical_key_for(field: str, title: str) -> str:
    if field != "feature":
        return f"field:{field}"
    if _is_website_title(title):
        return "feature:website"
    key = _feature_key(title)
    return f"feature:{re.sub(r'[^a-z0-9]+', '_', key).strip('_')}"


def _focus(field: str, title: str, value: str, quote: str) -> tuple[int, int]:
    if field == "payment_gateway":
        label = re.search(r"\b" + re.escape(value) + r"\b", quote, re.I) if value else None
        if label:
            return label.span()
    if field == "order_payment_method":
        cash = re.search(r"\bcash\b|\bpay\w* in person\b", quote, re.I)
        if cash:
            return cash.span()
    canonical = _feature_key(title)
    for name, pattern, _ in rules.FEATURES:
        if _norm(name) == canonical:
            match = re.search(pattern, quote, re.I)
            if match:
                return match.span()
    for word in re.findall(r"[a-zA-Z]{4,}", title):
        match = re.search(r"\b" + re.escape(word) + r"\b", quote, re.I)
        if match:
            return match.span()
    return 0, len(quote)


_HISTORY = re.compile(r"\b(?:(?:we|they|i)\s+(?:(?:have |had )?used|had|worked with)|on our old|previously|in the past)\b", re.I)
_EXCLUSION = re.compile(
    r"\b(?:no|neither|without|skip|exclude|omit|remove|drop|not needed|leave .+ out|keep .+ out|instead of)\b", re.I,
)
_DEFER = re.compile(r"\b(?:phase [2-9]|later|future|can wait|postpone|defer|after launch)\b", re.I)
_UNCERTAIN = re.compile(r"\b(?:around|approximately|roughly|about|could|might|maybe|undecided|asap|soon|quickly)\b", re.I)
_SCOPE_FIELDS = {"feature", "payment_gateway", "order_payment_method", "scope_detail"}


def _money(quote: str) -> set[int]:
    return {
        rules._money_to_paise(match[1], match[2])
        for pattern in (rules.BUDGET_CURRENCY_RE, rules.BUDGET_RE)
        for match in pattern.finditer(quote)
    } - {0}


def stated_budget_change(extraction: Extraction) -> tuple[int | None, str]:
    """An explicit ceiling can be reviewed when the model flags a conflict with agreed scope."""
    candidates = []
    for finding in extraction.findings:
        if finding.field != "budget" or finding.origin != "llm" or finding.category != "unclear":
            continue
        quote = finding.quote
        amount = re.search(r"\d[\d,.]*", quote)
        if (amount and re.search(r"\b(?:maximum budget|budget (?:is|will be)|(?:spend|budget) at most)\b", quote, re.I)
                and not _UNCERTAIN.search(quote) and scope_intent(quote, *amount.span()).action == "include"):
            candidates.extend((value, quote) for value in _money(quote))
    return candidates[0] if len({value for value, _ in candidates}) == 1 else (None, "")


def _validate_finding(source: str, item: AIItem) -> Finding | None:
    title, value = item.title.strip(), item.value.strip()
    field = item.field.lower().strip()
    if field not in VALID_FIELDS:
        return None
    vague = (field in {"deadline", "design_direction", "performance_target", "security_requirements", "acceptance_criteria"}
             and any(re.fullmatch(pattern, item.quote, re.I) for _, pattern, _ in rules.VAGUE))
    check = validate_quote(source, item.quote, allow_short=vague)
    if not title or not check.ok:
        return None
    if vague and not re.search(r"\b" + re.escape(item.quote) + r"\b", source):
        return None
    quote = source[check.start:check.end]
    label = title + " " + value
    grounded_title = title
    provider = next((name for name, pattern in rules.PAYMENT_PROVIDERS
                     if re.search(pattern, label, re.I) and re.search(pattern, quote, re.I)), None)
    if provider and (field == "payment_gateway" or value.lower() == provider.lower()
                     or re.search(r"\b(?:gateway|integration|provider|payment processor)\b", title, re.I)):
        field, title, value = "payment_gateway", provider, provider
    website_payment = not provider and bool(re.search(
        r"\bonline payments?\b|\bpay\b.*\b(?:on (?:the |our )?website|online)\b", quote, re.I,
    )) and bool(re.search(r"\bpay(?:ment)?s?\b", title, re.I))
    if website_payment and (field == "payment_gateway" or not re.search(r"\b(?:and|or)\b", title, re.I)):
        field, title = "feature", "Online payments"
    if field == "payment_gateway" and not provider and not re.search(r"\b(?:payments?|gateway|checkout)\b", quote, re.I):
        return None
    payment_method = next((name for name, pattern in rules.ORDER_PAYMENT_METHODS if pattern.search(quote)
                           and (field == "order_payment_method" or pattern.search(label))), None)
    if payment_method:
        field, title, value = "order_payment_method", "Order payment method", payment_method
    if field == "admin_scope" and _norm(title) in {"admin dashboard", "admin panel"}:
        field = "feature"
    if field in {"feature", "scope_detail"}:
        canonical = _feature_key(title)
        title = next((name for name, _, _ in rules.FEATURES if _norm(name) == canonical and name != "Website"), title)
        if field == "feature" and _is_website_title(title) and (
            rules.COLLECTIVE_SITE_REFERENCE.fullmatch(title) or rules.COLLECTIVE_SITE_REFERENCE.match(quote)
        ):
            return None

    amounts = _money(quote) if field == "budget" else set()
    grounded_detail = field == "scope_detail" and value and supports_claim(title, field, value, quote)
    if grounded_detail and not supports_claim(title, "feature", "", quote):
        title = "Scope detail"
    if field == "budget":
        if not amounts:
            return None
        title = "Client budget"
    elif not (website_payment or vague or payment_method or grounded_detail
              or supports_claim(grounded_title, field, "" if field in _SCOPE_FIELDS and field != "payment_gateway"
                                else value, quote)
              or (field == "feature" and any(
                  _norm(name) == _norm(title) and re.search(pattern, quote, re.I)
                  for name, pattern, _ in rules.FEATURES
              ))):
        return None

    start, end = _focus(field, title, value, quote)
    intent = None
    action = item.intent or {"confirmed": "include", "excluded": "exclude", "unclear": "unclear"}[item.category]
    local = scope_intent(source, check.start + start, check.start + end, provider=field == "payment_gateway")
    category = item.category
    if field in _SCOPE_FIELDS:
        if field == "payment_gateway" and local.action == "background":
            return None
        if field in {"feature", "scope_detail"} and _HISTORY.search(quote) and not re.search(
            r"\b(?:build|add|create|replace|migrate|redesign|retain|reuse)\b", quote, re.I
        ):
            return None
        if local.action in {"conditional", "defer", "unclear"} and action in {"include", "replace"}:
            action = local.action
        if (field == "feature" and title == "Online payments" and (action == "exclude" or local.action == "exclude")
                and re.search(r"\b(?:instead of|replace|switch)\b", quote, re.I) and not _EXCLUSION.search(
                    re.sub(r"\binstead of\b", "", quote, flags=re.I))):
            return None
        if local.action == "exclude":
            action = "exclude"
        if action == "exclude" and local.action != "exclude" and not _EXCLUSION.search(quote):
            action = "unclear"
        phase = item.phase if item.phase and item.phase in quote else local.phase
        condition = item.condition if item.condition and item.condition in quote else local.condition
        if action == "defer" and not (phase or _DEFER.search(quote)):
            action = "unclear"
        if action == "conditional" and not (condition or local.action == "conditional"):
            action = "unclear"
        # Local evidence can extend a short provider quote with a trailing exclusion.
        if (action != "include" or field == "payment_gateway") and action == local.action and local.start <= check.start and local.end >= check.end:
            quote, check.start, check.end = local.quote, local.start, local.end
        intent = ScopeIntent(action, quote, check.start, check.end, phase, condition)
        category = intent.category
    elif category == "confirmed" and (
        vague or classify_modifier(source, check.start + start, check.start + end) != "plain"
        or (field in {"budget", "deadline"} and _UNCERTAIN.search(quote))
    ):
        category = "unclear"

    if field == "budget":
        category = "unclear" if len(amounts) > 1 else category
        value = rules._fmt_inr(next(iter(amounts))) if len(amounts) == 1 else "Needs confirmation"
    elif field == "scope_detail" or not value:
        value = quote
    elif field == "content_ownership" and _norm(value) != _norm(quote):
        value = quote

    explanation = item.explanation.strip()
    if intent and category == "unclear" and (intent.phase or intent.condition):
        explanation = rules.describe_intent(title, intent)
    return Finding(field, title, value[:300], category, quote, check.start, check.end,
                   explanation=explanation[:400], origin="llm",
                   priority=4 if field == "feature" and category == "unclear" else 3,
                   canonical_key=canonical_key_for(field, title), intent=intent)


def _populate_facts(ex: Extraction) -> None:
    confirmed = [f for f in ex.findings if f.category == "confirmed"]
    features = {f.title for f in confirmed if f.field == "feature"}
    ex.has_payments = "Online payments" in features
    ex.has_admin = "Admin dashboard" in features
    ex.has_ecommerce = "E-commerce store" in features
    ex.has_website = ex.has_ecommerce or any(_is_website_title(title) for title in features)
    ex.has_mobile = bool(features & {"Mobile support", "Mobile app"})
    for field in ("budget", "payment_gateway", "deadline", "page_count"):
        matches = [f for f in confirmed if f.field == field]
        if len({_norm(f.value) for f in matches}) > 1:
            for finding in matches:
                finding.category = "unclear"
                finding.explanation = "The client gave conflicting values. Confirm which one applies."
            continue
        if not matches or any(f.field == field and f.category == "unclear" for f in ex.findings):
            continue
        finding = matches[0]
        if field == "budget":
            ex.budget_paise, = _money(finding.quote)
            ex.budget_quote = finding.quote
        elif field == "payment_gateway":
            ex.payment_provider, ex.payment_quote = finding.value, finding.quote
        elif field == "deadline":
            ex.deadline_text, ex.deadline_quote = finding.value, finding.quote
        elif number := re.search(r"\b\d+\b", finding.value):
            ex.page_count = int(number[0])

    required = {
        "budget": "Client budget", "deadline": "Delivery deadline", "hosting": "Hosting and domain",
        "content_ownership": "Content ownership", "acceptance_criteria": "Acceptance criteria",
        "definition_of_done": "Definition of done",
    }
    if ex.has_website:
        required["page_count"] = "Page count"
    if ex.has_payments:
        required["payment_gateway"] = "Payment provider"
    if ex.has_admin:
        required["admin_scope"] = "Admin dashboard scope"
    if ex.has_mobile:
        required["mobile_platform"] = "Mobile support scope"
    fields = {f.field for f in ex.findings}
    ex.findings.extend(rules._missing(field, title, "The client did not specify this decision.")
                       for field, title in required.items() if field not in fields)
    order = {"confirmed": 0, "unclear": 1, "excluded": 2, "missing": 3}
    ex.findings.sort(key=lambda f: (order[f.category], f.title))


def validate_model_findings(source: str, ai_items: list[dict]) -> tuple[Extraction, dict]:
    """Build the workspace interpretation from evidence-backed model findings."""
    extraction = Extraction()
    stats = {"ai_returned": len(ai_items), "ai_accepted": 0, "ai_rejected_quote": 0,
             "ai_downgraded": 0, "ai_duplicate": 0}
    indexed = {}
    for raw in ai_items:
        try:
            item = AIItem.model_validate(raw)
        except ValidationError:
            stats["ai_rejected_quote"] += 1
            continue
        finding = _validate_finding(source, item)
        if not finding:
            stats["ai_rejected_quote"] += 1
            continue
        key = (finding.field, _feature_key(finding.title) if finding.field == "feature" else _norm(finding.title))
        if finding.field in SINGLE_FACTS or finding.field == "scope_detail":
            key += (_norm(finding.value),)
        previous = indexed.get(key)
        if previous:
            stats["ai_duplicate"] += 1
            if previous.category != finding.category:
                if {previous.category, finding.category} == {"confirmed", "excluded"}:
                    finding.category = "unclear"
                    finding.intent = ScopeIntent("unclear", finding.quote, finding.start, finding.end)
                    finding.explanation = "The evidence points to different scope decisions. Confirm before pricing."
                elif previous.category != "confirmed":
                    continue
            else:
                continue
        indexed[key] = finding
        if item.category == "confirmed" and finding.category != "confirmed":
            stats["ai_downgraded"] += 1
    extraction.findings = list(indexed.values())
    budget_quotes = [f for f in extraction.findings if f.field == "budget"]
    explicit_amounts = {
        rules._money_to_paise(match[1], match[2])
        for match in rules.BUDGET_RE.finditer(source)
        if re.match(r"budget\b", match[0], re.I)
    }
    if budget_quotes and len(explicit_amounts) > 1:
        for finding in budget_quotes:
            finding.category = "unclear"
            finding.explanation = "The request states multiple budgets. Confirm which one applies."
    stats["ai_accepted"] = len(extraction.findings)
    exclusion = rules.collective_payment_exclusion(source)
    if exclusion and not any(
        f.field == "feature" and f.title == exclusion.title and f.category == "excluded"
        for f in extraction.findings
    ):
        extraction.findings.append(exclusion)
        for finding in extraction.findings:
            if finding.field == "feature" and finding.title == exclusion.title and finding.category == "confirmed":
                finding.category = "unclear"
                finding.intent = ScopeIntent("unclear", finding.quote, finding.start, finding.end)
                finding.explanation = "Confirm the payment scope because the request also excludes it for both sites."
    _populate_facts(extraction)
    return extraction, stats


def verify_unclear(extraction: Extraction, source: str, context: str = "") -> dict:
    candidates = {
        index: finding for index, finding in enumerate(extraction.findings)
        if finding.category == "unclear" and 0 <= finding.start < finding.end
        and source[finding.start:finding.end] == finding.quote
        and finding.end <= settings.max_ai_input_chars
    }
    if not candidates:
        return {"status": "no_candidates", "approved": 0}
    try:
        reviews = ai.review_unclear_requirements([
            {"id": index, "field": finding.field, "title": finding.title,
             "quote": finding.quote, "interpretation": finding.explanation}
            for index, finding in candidates.items()
        ], source, mask_directives(context))
    except ai.AIUnavailable as exc:
        log.info("Unclear requirements review unavailable: %s", exc)
        return {"status": "unavailable", "approved": 0}

    by_id: dict[int, list[dict]] = {}
    for review in reviews:
        if isinstance(review, dict) and type(review.get("id")) is int and review["id"] in candidates:
            by_id.setdefault(review["id"], []).append(review)
    approved = 0
    for index, votes in by_id.items():
        if len(votes) != 1:
            continue
        finding = candidates[index]
        if finding.intent and (finding.intent.phase or finding.intent.condition):
            continue
        if votes[0].get("approved") is False:
            finding.origin = REJECTED_UNCLEAR
            continue
        if votes[0].get("approved") is not True:
            continue
        statement = votes[0].get("statement")
        if not isinstance(statement, str):
            continue
        statement = " ".join(statement.split())
        if (not 8 <= len(statement) <= 400 or mask_directives(statement) != statement
                or re.search(r"https?://|<[^>]*>|\?\s*$", statement, re.I)):
            continue
        finding.explanation = statement
        finding.origin = REVIEWED_UNCLEAR
        approved += 1
    return {"status": "ok", "approved": approved}


def analyze(source: str, use_ai: bool = True, context: str = "") -> tuple[Extraction, dict]:
    """Run the full extraction pipeline. Returns (extraction, diagnostics)."""
    diag = {"engine": "rules", "model": "rules-engine", "ai_status": "disabled", "ai_detail": "", **{
        "ai_returned": 0, "ai_accepted": 0, "ai_rejected_quote": 0,
        "ai_downgraded": 0, "ai_duplicate": 0,
    }}
    source = mask_directives(source)
    if not use_ai:
        diag["ai_status"] = "off"
        return rules.extract(source), diag
    if not ai.is_configured():
        diag["ai_status"] = "not_configured"
        diag["ai_detail"] = "AI is disabled or the selected provider key is not configured, so the deterministic engine produced this analysis."
        return rules.extract(source), diag

    try:
        items, model, primary_error = ai.extract_with_backup(source, context)
        extraction, stats = validate_model_findings(source, items)
        diag.update(stats)
        diag["engine"] = "ai"
        diag["model"] = model
        if primary_error:
            diag["primary_ai_detail"] = primary_error
        diag["ai_status"] = "ok"
        diag["unclear_review"] = verify_unclear(extraction, source, context)
        return extraction, diag
    except ai.AIUnavailable as exc:
        diag["ai_status"] = "failed"
        diag["ai_detail"] = str(exc)
        log.warning("AI unavailable: %s", exc)
        return rules.extract(source), diag
    except Exception as exc:  # noqa: BLE001 - never break the request path
        diag["ai_status"] = "failed"
        diag["ai_detail"] = "AI analysis failed unexpectedly."
        log.exception("AI analysis failed: %s", exc)
        return rules.extract(source), diag
