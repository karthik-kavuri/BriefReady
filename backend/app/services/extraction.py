"""Hybrid extraction: deterministic rules + LLM, merged conservatively."""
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
    "order_payment_method",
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
            descriptors = {"patient", "table", "clinic", "photographer", "restaurant", "product",
                           "online", "client", "later", "no", "system", "website", "app", "portal",
                           "store", "flow", "feature", "processing", "integration", "functionality",
                           "required", "support", "modern", "a", "an", "with", "without", "not", "needed", "shopping", "browsing"}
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


def _duplicate(existing: Finding, title: str, field: str, category: str,
               start: int, end: int, quote: str) -> bool:
    if existing.category == "missing":
        return False
    if existing.field == field and existing.title.startswith("Conflicting"):
        return True
    if existing.category != category:
        return False
    if field == "feature" and existing.field == "feature":
        return _feature_key(existing.title) == _feature_key(title)
    if existing.field != field:
        return False
    if _norm(existing.title) == _norm(title):
        return True
    overlap = min(existing.end, end) > max(existing.start, start)
    if field in SINGLE_FACTS and overlap:
        return True
    if existing.title.startswith("Vague term:") and overlap:
        return _norm(existing.value) in _norm(title + " " + quote)
    return False


def merge(source: str, rule_extraction: Extraction, ai_items: list[dict]) -> tuple[Extraction, dict]:
    """Add AI findings that survive evidence and semantic validation."""
    stats = {"ai_returned": len(ai_items), "ai_accepted": 0, "ai_rejected_quote": 0,
             "ai_downgraded": 0, "ai_duplicate": 0}

    for item in ai_items:
        try:
            item = AIItem.model_validate(item).model_dump()
        except ValidationError:
            stats["ai_rejected_quote"] += 1
            continue
        title = str(item.get("title", "")).strip()
        quote = str(item.get("quote", "")).strip()
        category = str(item.get("category", "")).strip().lower()
        field = str(item.get("field", "other")).strip().lower()
        model_action = item.get("intent")
        if field in {"feature", "payment_gateway", "order_payment_method"}:
            if model_action == "exclude":
                category = "excluded"
            elif model_action in {"defer", "conditional", "unclear"}:
                category = "unclear"
        if not title or category not in SEVERITY:
            continue
        if field not in VALID_FIELDS:
            field = "feature"
        if len(title) > 70:
            title = title[:67] + "..."

        # 1. Evidence gate: the quote must exist in the source.
        check = validate_quote(source, quote)
        if not check.ok:
            stats["ai_rejected_quote"] += 1
            log.info("rejected AI quote: %s", check.reason)
            continue

        # Store the source's exact characters after tolerant matching.
        quote = source[check.start:check.end]

        # A canonical duplicate adds no claim; retain the already verified finding.
        if any(_duplicate(f, title, field, category, check.start, check.end, quote)
               for f in rule_extraction.findings):
            stats["ai_duplicate"] += 1
            continue

        # 1b. Semantic relevance gate: reject quotes that do not support the claim.
        if not supports_claim(title, field, str(item.get("value", "")), quote):
            stats["ai_rejected_quote"] += 1
            log.info("rejected AI item without semantic support: %s", title)
            continue

        # 2. Semantic gate: negation and conditionals outrank the model's label.
        focus_start, focus_end = check.start, check.end
        if field == "payment_gateway" and item.get("value"):
            provider = re.search(r"\b" + re.escape(str(item["value"]).strip()) + r"\b", quote, re.I)
            if provider:
                focus_start, focus_end = check.start + provider.start(), check.start + provider.end()
        if field == "feature":
            for _, pattern, _ in rules.FEATURES:
                if re.search(pattern, title, re.I):
                    focus = re.search(pattern, quote, re.I)
                    if focus:
                        focus_start, focus_end = check.start + focus.start(), check.start + focus.end()
                        break
            if (focus_start, focus_end) == (check.start, check.end):
                words = re.findall(r"[a-zA-Z]{4,}", title)
                for word in words:
                    focus = re.search(r"\b" + re.escape(word) + r"\b", quote, re.I)
                    if focus:
                        focus_start, focus_end = check.start + focus.start(), check.start + focus.end()
                        break
        modifier = classify_modifier(source, focus_start, focus_end)
        if modifier == "negated" and category != "excluded":
            category = "excluded"
            stats["ai_downgraded"] += 1
        elif modifier in {"conditional", "uncertain"} and category == "confirmed":
            category = "unclear"
            stats["ai_downgraded"] += 1

        # Provider labels must describe an actual gateway, not the act of paying.
        if field in {"feature", "integrations"} and re.search(
                r"(?:online|website|on-site)\s+payments?|payments?.*(?:online|website)", title, re.I):
            field, title = "feature", "Online payments"
        known_provider = any(re.search(pattern, title + " " + str(item.get("value", "")), re.I)
                             for _, pattern in rules.PAYMENT_PROVIDERS)
        if re.search(r"\bcash on delivery\b", title + " " + str(item.get("value", "")), re.I):
            # The deterministic rule retains the payment method as a fact, not a priced feature.
            continue
        if known_provider or (title == "Online payments" and not re.search(r"\b(?:on[- ]site|online|website|upi|payment gateway)\b", quote, re.I)):
            # Named gateways have already been assessed separately from the payment capability.
            stats["ai_duplicate"] += 1
            continue
        if field == "payment_gateway" and re.search(
                r"\b(?:pay|payment)\w*.*\b(?:on the website|online)\b", quote, re.I):
            field, title = "feature", "Online payments"
        canonical_title = _feature_key(title)
        known_features = {_norm(name) for name, _, _ in rules.FEATURES}
        if field != "feature" and canonical_title in known_features:
            field = "feature"
        # A plain model label cannot promote the same evidence already known
        # to be vague, conditional, or approximate.
        if category == "confirmed" and any(
                f.field == field and f.category == "unclear" and f.quote
                and (check.start <= f.start and check.end >= f.end
                     or f.start <= check.start and f.end >= check.end)
                for f in rule_extraction.findings):
            category = "unclear"
            stats["ai_downgraded"] += 1
        if field == "feature":
            canonical = _feature_key(title)
            for name, _, _ in rules.FEATURES:
                if _norm(name) == canonical:
                    title = name
                    break

        intent = None
        if field in {"feature", "payment_gateway", "order_payment_method"}:
            intent = scope_intent(source, focus_start, focus_end, provider=field == "payment_gateway")
            if intent.action == "background":
                continue
            model_nonbinding = model_action in {"exclude", "defer", "conditional", "unclear"}
            if intent.action == "include" and model_nonbinding:
                intent = ScopeIntent("unclear", intent.quote, intent.start, intent.end, intent.phase, intent.condition)
                for existing in rule_extraction.findings:
                    if existing.field == field and existing.category == "confirmed" and existing.intent and (
                        existing.intent.start == intent.start and _feature_key(existing.title) == _feature_key(title)
                    ):
                        existing.category, existing.intent = "unclear", intent
                        existing.explanation = rules.describe_intent(existing.title, intent)
                        existing.quote, existing.start, existing.end = intent.quote, intent.start, intent.end
            if intent.category != "confirmed":
                category = intent.category
            elif category == "excluded" or (category == "unclear" and model_action is not None):
                intent = ScopeIntent("unclear", intent.quote, intent.start, intent.end, intent.phase, intent.condition)
                category = "unclear"
            if category != "confirmed" or field == "payment_gateway":
                quote = intent.quote
                check.start, check.end = intent.start, intent.end

        ckey = canonical_key_for(field, title)
        if ckey == "feature:website":
            merged_site = False
            for existing in rule_extraction.findings:
                if existing.category == "missing" or not existing.canonical_key.startswith("feature:website"):
                    continue
                overlap = min(existing.end, check.end) > max(existing.start, check.start)
                same_site_mention = overlap or (
                    existing.title.lower() == "website" or title.lower() == "website"
                )
                if same_site_mention and existing.category == category:
                    if existing.title.lower() == "website" and title.lower() != "website":
                        existing.title = title[:80]
                        existing.quote = quote
                        existing.start = check.start
                        existing.end = check.end
                    stats["ai_duplicate"] += 1
                    merged_site = True
                    break
            if merged_site:
                continue
            if any(f.canonical_key.startswith("feature:website") for f in rule_extraction.findings):
                slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
                ckey = f"feature:website:{slug}"

        if field in {"budget", "page_count", "deadline"} and any(
            f.field == field and f.category != "missing" for f in rule_extraction.findings
        ):
            stats["ai_duplicate"] += 1
            continue

        if any(_duplicate(f, title, field, category, check.start, check.end, quote)
               for f in rule_extraction.findings):
            stats["ai_duplicate"] += 1
            continue
        rule_extraction.findings = [f for f in rule_extraction.findings
                                   if not (f.field == field and f.category == "missing")]

        finding = Finding(
            field=field,
            title=title[:80],
            value=str(item.get("value", "") or (quote if field != "feature" else ""))[:300],
            category=category,
            quote=quote,
            start=check.start,
            end=check.end,
            explanation=str(item.get("explanation", "") or "Identified by the language model and verified against the request.")[:400],
            confidence=0.72,
            origin="llm",
            canonical_key=ckey,
            intent=intent,
        )
        rule_extraction.findings.append(finding)
        stats["ai_accepted"] += 1

    confirmed_features = {f.title for f in rule_extraction.findings if f.field == "feature" and f.category == "confirmed"}
    rule_extraction.has_payments = "Online payments" in confirmed_features
    rule_extraction.has_admin = "Admin dashboard" in confirmed_features
    confirmed_providers = [f for f in rule_extraction.findings if f.field == "payment_gateway" and f.category == "confirmed"]
    if len(confirmed_providers) == 1:
        rule_extraction.payment_provider = confirmed_providers[0].value
        rule_extraction.payment_quote = confirmed_providers[0].quote
    else:
        rule_extraction.payment_provider = rule_extraction.payment_quote = ""
        for finding in confirmed_providers:
            finding.category = "unclear"
            finding.intent = ScopeIntent("unclear", finding.quote, finding.start, finding.end)
            finding.explanation = "More than one provider was named. Confirm which provider to use."
    for required, enabled in [("payment_gateway", rule_extraction.has_payments),
                              ("admin_scope", rule_extraction.has_admin)]:
        if enabled and not any(f.field == required for f in rule_extraction.findings):
            rule_extraction.findings.append(rules._missing(required,
                "Payment provider" if required == "payment_gateway" else "Admin dashboard scope",
                "The feature is requested but its details are not specified."))
    order = {"confirmed": 0, "unclear": 1, "excluded": 2, "missing": 3}
    rule_extraction.findings.sort(key=lambda f: (order.get(f.category, 9), -f.confidence, f.title))
    return rule_extraction, stats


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
    extraction = rules.extract(source)

    if not use_ai:
        diag["ai_status"] = "off"
        return extraction, diag
    if not ai.is_configured():
        diag["ai_status"] = "not_configured"
        diag["ai_detail"] = "AI is disabled or the selected provider key is not configured, so the deterministic engine produced this analysis."
        return extraction, diag

    try:
        items = ai.extract_requirements(source, context=context) if context else ai.extract_requirements(source)
        extraction, stats = merge(source, extraction, items)
        diag.update(stats)
        diag["engine"] = "hybrid"
        diag["model"] = ai.model_name()
        diag["ai_status"] = "ok"
        diag["unclear_review"] = verify_unclear(extraction, source, context)
        return extraction, diag
    except ai.AIUnavailable as exc:
        diag["ai_status"] = "failed"
        diag["ai_detail"] = str(exc)
        log.warning("AI unavailable: %s", exc)
        return extraction, diag
    except Exception as exc:  # noqa: BLE001 - never break the request path
        diag["ai_status"] = "failed"
        diag["ai_detail"] = "AI analysis failed unexpectedly."
        log.exception("AI analysis failed: %s", exc)
        return extraction, diag
