"""Clarification question generation.

Questions are derived from the actual findings, never from a fixed project
script. Each question keeps a link back to the requirement that caused it.
"""
from __future__ import annotations

import re

from app.services.rules import MISSING_LIBRARY, Extraction, Finding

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
            elif f.field == "content_ownership":
                text = "Who will prepare the remaining content, and when will it be ready?"
            elif f.field == "payment_gateway":
                text = "Is the named payment provider needed in this scope or only a future possibility?"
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
