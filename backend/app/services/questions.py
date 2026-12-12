"""Clarification question generation.

Questions are derived from the actual findings, never from a fixed project
script. Each question keeps a link back to the requirement that caused it.
"""
from __future__ import annotations

import re

from app.services import ai
from app.services.evidence import classify_modifier, supports_claim, validate_quote
from app.services.rules import MISSING_LIBRARY, Extraction, Finding

PROTECTED_FIELDS = {
    "budget", "deadline", "scope", "feature", "acceptance_criteria", "definition_of_done",
}

TEMPLATES: dict[str, str] = {
    "budget": "What is the maximum budget you can approve for this project?",
    "deadline": "What is the exact date you need this live by?",
    "payment_gateway": "Which payment provider should be used (for example Razorpay, Stripe or PayU)?",
    "page_count": "Which pages are required, and how many in total?",
    "hosting": "Who will provide hosting and the domain name?",
    "content_ownership": "Who will supply the text, images and product data?",
    "acceptance_criteria": "What has to be true for you to accept the work as complete?",
    "definition_of_done": "Does \u201cfinished\u201d mean review, launch, or handover with documentation?",
    "design_direction": "Do you have reference sites, brand colours or a visual style I should follow?",
    "performance_target": "What performance target matters, and on which devices?",
    "security_requirements": "Are there specific security or compliance requirements?",
    "integrations": "Does this need to connect to any system you already use?",
    "admin_scope": "What should the admin area let you manage?",
    "mobile_platform": "Which devices must be supported, and does mobile mean responsive layout or an app?",
    "maintenance": "Do you expect maintenance or support after launch?",
}

VAGUE_QUESTION = {
    "design": 'You described the design as \u201c{term}\u201d \u2014 which reference sites or visual styles should I follow?',
    "deadline": 'You said \u201c{term}\u201d \u2014 what is the exact date you need this live by?',
    "usability": 'You asked for \u201c{term}\u201d \u2014 what task should a user be able to complete without help?',
    "technical": 'You asked for \u201c{term}\u201d \u2014 what measurable target should we test against?',
}

MAX_QUESTIONS = 12


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def generate(extraction: Extraction) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()

    for f in extraction.findings:
        if f.category not in {"unclear", "missing"}:
            continue
        text = ""
        priority = f.priority or 3

        if f.category == "missing":
            lib = MISSING_LIBRARY.get(f.field)
            text = lib[0] if lib else TEMPLATES.get(f.field, f"What should we confirm about {f.title.lower()}?")
            if lib:
                priority = lib[1]
        elif f.title.startswith("Conflicting"):
            text = ("The request contains conflicting " + ("budget amounts" if f.field == "budget" else "delivery dates") + ". Which one should we use?")
            priority = 5
        elif not f.title.startswith("Vague term:"):
            if f.field == "feature":
                text = f'Is “{f.title}” included in this scope, deferred until later, or excluded?'
                priority = 4
            elif f.field == "content_ownership":
                text = "Who will prepare the remaining content, and when will it be ready?"
                priority = MISSING_LIBRARY.get(f.field, ("", 3, ""))[1]
            elif f.field == "payment_gateway":
                text = "Is the named payment provider needed in this scope or only a future possibility?"
                priority = MISSING_LIBRARY.get(f.field, ("", 3, ""))[1]
            else:
                text = TEMPLATES.get(f.field, f"What should we confirm about {f.title.lower()}?")
                priority = MISSING_LIBRARY.get(f.field, ("", 3, ""))[1]
        else:
            label = ""
            m = re.search(r"\u201c([^\u201d]+)\u201d", f.title)
            if m:
                label = m.group(1)
            else:
                label = f.value or f.title
            group = "design"
            if f.field == "deadline":
                group = "deadline"
            elif f.field in {"acceptance_criteria", "definition_of_done"}:
                group = "usability"
            elif f.field in {"performance_target", "security_requirements"}:
                group = "technical"
            template = VAGUE_QUESTION[group]
            text = template.format(term=label)
            # The field's own importance wins over the generic vague priority.
            priority = MISSING_LIBRARY.get(f.field, ("", 3, ""))[1]

        text = _clean(text)
        key = text.lower()
        if not text or key in seen:
            continue
        seen.add(key)
        out.append({
            "text": text,
            "field": f.field if f.category == "missing" else (f.field or "other"),
            "priority": max(1, min(5, priority)),
            "requirement_title": f.title,
            "requirement_quote": f.quote,
            "_contextual": f.category == "unclear",
        })

    # One question per field. A contextual "you said modern" question reads
    # better than the generic library wording for the same gap, so on an equal
    # priority the wording that quotes the client wins.
    best: dict[str, dict] = {}
    for q in out:
        decision_key = q["field"] + (":" + q["requirement_title"] if q["field"] == "feature" else "")
        current = best.get(decision_key)
        if current is None or (q["priority"], q["_contextual"]) > (
            current["priority"], current["_contextual"]
        ):
            best[decision_key] = q
    out = list(best.values())
    for q in out:
        q.pop("_contextual", None)

    out.sort(key=lambda q: (-q["priority"], q["text"]))
    return out[:MAX_QUESTIONS]


def for_new_feature(name: str) -> dict:
    return {
        "text": _clean(f"Should \u201c{name}\u201d be added to the agreed scope, and at what price?"),
        "field": "scope",
        "priority": 4,
        "requirement_title": f"Proposed addition: {name}",
        "requirement_quote": "",
    }


def review_and_filter(
    candidates: list[dict],
    client_text: str,
    context: str = "",
    use_ai: bool = True,
) -> tuple[list[dict], dict]:
    """Batch-review candidate questions with AI and validate every decision in code.

    Each candidate may carry an optional `id` (defaults to C1..Cn).
    Never drops protected unresolved questions without valid source evidence.
    On AI failure or invalid output, keeps the deterministic candidates as-is.
    """
    diag = {"review_status": "skipped", "kept": len(candidates), "dropped": 0, "rewritten": 0}
    if not candidates or not use_ai or not ai.is_configured():
        return candidates, diag

    tagged: list[dict] = []
    by_id: dict[str, dict] = {}
    for idx, cand in enumerate(candidates, start=1):
        cid = str(cand.get("id") or f"C{idx}")
        row = {
            "id": cid,
            "field": cand.get("field", "general"),
            "text": cand.get("text", ""),
            "default_priority": int(cand.get("priority", 3)),
            "status": cand.get("status", "open"),
        }
        tagged.append(row)
        by_id[cid] = cand

    try:
        raw_reviews = ai.review_questions(tagged, client_text, context=context)
    except Exception:
        diag["review_status"] = "fallback"
        return candidates, diag

    if not isinstance(raw_reviews, list):
        diag["review_status"] = "fallback"
        return candidates, diag

    reviews_by_id: dict[str, dict] = {}
    for rev in raw_reviews:
        if not isinstance(rev, dict):
            continue
        cid = str(rev.get("id", "")).strip()
        if cid in by_id and cid not in reviews_by_id:
            reviews_by_id[cid] = rev

    kept: list[dict] = []
    dropped_ids: set[str] = set()
    for idx, cand in enumerate(candidates, start=1):
        cid = str(cand.get("id") or f"C{idx}")
        rev = reviews_by_id.get(cid)
        if not rev:
            kept.append(cand)
            continue

        decision = str(rev.get("decision", "keep")).strip().lower()
        if decision not in {"keep", "rewrite", "duplicate", "already_answered", "not_applicable"}:
            decision = "keep"

        try:
            prio = int(rev.get("priority", cand.get("priority", 3)))
        except (TypeError, ValueError):
            prio = int(cand.get("priority", 3))
        prio = max(1, min(5, prio))

        field = str(cand.get("field", "general"))
        ev_quote = str(rev.get("evidence_quote", "") or "").strip()

        if decision == "duplicate":
            dup_of = str(rev.get("duplicate_of", "") or "").strip()
            if dup_of in by_id and dup_of != cid and dup_of not in dropped_ids:
                dropped_ids.add(cid)
                diag["dropped"] += 1
                continue
            decision = "keep"

        if decision in {"already_answered", "not_applicable"}:
            chk = validate_quote(client_text, ev_quote)
            if not chk.ok:
                decision = "keep"
            elif decision == "not_applicable" and field in PROTECTED_FIELDS:
                # Protected unresolved decisions can only be dismissed if explicitly negated.
                if classify_modifier(client_text, chk.start, chk.end) != "negated":
                    decision = "keep"
            elif decision == "already_answered":
                if not supports_claim(field, field, cand.get("text", ""), client_text[chk.start:chk.end]):
                    decision = "keep"

            if decision in {"already_answered", "not_applicable"}:
                dropped_ids.add(cid)
                diag["dropped"] += 1
                continue

        updated = dict(cand)
        updated["priority"] = prio
        if decision == "rewrite":
            new_text = _clean(str(rev.get("rewritten_text", "") or ""))
            if 8 <= len(new_text) <= 400:
                updated["text"] = new_text
                diag["rewritten"] += 1
        kept.append(updated)

    kept.sort(key=lambda q: (-int(q.get("priority", 3)), q.get("text", "")))
    diag["review_status"] = "ok"
    diag["kept"] = len(kept)
    return kept, diag
