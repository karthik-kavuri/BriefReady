"""Hybrid extraction: deterministic rules + LLM, merged conservatively."""
from __future__ import annotations

import logging
import re

from app.services import ai, rules
from app.schemas import AIItem
from pydantic import ValidationError
from app.services.evidence import classify_modifier, validate_quote
from app.services.rules import Extraction, Finding

log = logging.getLogger("briefready.extraction")

SEVERITY = {"excluded": 0, "unclear": 1, "confirmed": 2}
VALID_FIELDS = {
    "feature", "budget", "deadline", "page_count", "payment_gateway", "hosting",
    "content_ownership", "acceptance_criteria", "definition_of_done", "design_direction",
    "performance_target", "security_requirements", "integrations", "admin_scope",
    "mobile_platform", "maintenance", "other",
}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def _key(f: Finding) -> str:
    return _norm(f.title)


def merge(source: str, rule_extraction: Extraction, ai_items: list[dict]) -> tuple[Extraction, dict]:
    """Add AI findings that survive evidence and semantic validation."""
    stats = {"ai_returned": len(ai_items), "ai_accepted": 0, "ai_rejected_quote": 0,
             "ai_downgraded": 0, "ai_duplicate": 0}
    existing = {_key(f) for f in rule_extraction.findings}
    existing_titles = " | ".join(existing)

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

        # 2. Semantic gate: negation and conditionals outrank the model's label.
        modifier = classify_modifier(source, check.start, check.end)
        if modifier == "negated" and category != "excluded":
            category = "excluded"
            stats["ai_downgraded"] += 1
        elif modifier in {"conditional", "uncertain"} and category == "confirmed":
            category = "unclear"
            stats["ai_downgraded"] += 1

        # 3. Dedupe against rule findings (title or strong overlap).
        key = _norm(title)
        if key in existing or key in existing_titles:
            stats["ai_duplicate"] += 1
            continue
        if any(key and key in e for e in existing if len(key) > 5):
            stats["ai_duplicate"] += 1
            continue

        finding = Finding(
            field=field,
            title=title[:80],
            value=str(item.get("value", "") or "")[:300],
            category=category,
            quote=quote,
            start=check.start,
            end=check.end,
            explanation=str(item.get("explanation", "") or "Identified by the language model and verified against the request.")[:400],
            confidence=0.72,
            origin="llm",
        )
        rule_extraction.findings.append(finding)
        existing.add(key)
        stats["ai_accepted"] += 1

    order = {"confirmed": 0, "unclear": 1, "excluded": 2, "missing": 3}
    rule_extraction.findings.sort(key=lambda f: (order.get(f.category, 9), -f.confidence, f.title))
    return rule_extraction, stats


def analyze(source: str, use_ai: bool = True) -> tuple[Extraction, dict]:
    """Run the full extraction pipeline. Returns (extraction, diagnostics)."""
    diag = {"engine": "rules", "model": "rules-engine", "ai_status": "disabled", "ai_detail": "", **{
        "ai_returned": 0, "ai_accepted": 0, "ai_rejected_quote": 0,
        "ai_downgraded": 0, "ai_duplicate": 0,
    }}
    extraction = rules.extract(source)

    if not use_ai:
        diag["ai_status"] = "off"
        return extraction, diag
    if not ai.is_configured():
        diag["ai_status"] = "not_configured"
        diag["ai_detail"] = "GEMINI_API_KEY is not set, so the deterministic engine produced this analysis."
        return extraction, diag

    try:
        items = ai.extract_requirements(source)
        extraction, stats = merge(source, extraction, items)
        diag.update(stats)
        diag["engine"] = "hybrid"
        diag["model"] = ai.model_name()
        diag["ai_status"] = "ok"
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
