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
    "acceptance_criteria": "What should we show you working before you sign off?",
    "definition_of_done": "What should we hand over at launch, such as source files, account access, or a short guide?",
    "design_direction": "Do you have reference sites, brand colours or a visual style I should follow?",
    "performance_target": "Which page or action needs to be fast, and how long is acceptable?",
    "security_requirements": "Who should be allowed to see or change private information?",
    "integrations": "Does this need to connect to any system you already use?",
    "admin_scope": "What should the admin area let you manage?",
    "mobile_platform": "Should people use this in their phone browser, or do they need an app to install?",
    "maintenance": "Do you expect maintenance or support after launch?",
}

VAGUE_QUESTION = {
    "design": 'You described the design as \u201c{term}\u201d \u2014 which reference sites or visual styles should I follow?',
    "deadline": 'You said \u201c{term}\u201d \u2014 what is the exact date you need this live by?',
    "usability": 'You asked for \u201c{term}\u201d \u2014 what task should a user be able to complete without help?',
    "technical": 'You asked for \u201c{term}\u201d \u2014 what measurable target should we test against?',
}

MAX_QUESTIONS = 24

# Ask about distinct decisions only when the client has requested the feature.
# The last pattern recognises common ways the brief already answers the question.
FEATURE_QUESTIONS = (
    ("Product catalogue", "product_variants", 4, "Do products come in different sizes or colours, and should stock be tracked for each option?", r"\b(?:sizes? (?:and|or) colou?rs?|no variants|stock per variant)\b"),
    ("Product catalogue", "catalogue_upload", 3, "Who will add the first products to the store, and roughly how many are there?", r"\b(?:we|i|you) (?:will |can )?(?:upload|enter|add|import) (?:the |all )?(?:first |initial )?products\b"),
    ("Online payments", "refund_workflow", 4, "Should staff be able to issue refunds in the admin area, or will they do that in the payment provider's dashboard?", r"\b(?:refunds? (?:in|from|through|via)|no refunds?)\b"),
    ("Online payments", "failed_payments", 3, "If a payment fails, can the customer try again without starting over?", r"\b(?:retry (?:a |the )?payment|retry without|no payment retries)\b"),
    ("Checkout flow", "guest_checkout", 4, "Can customers place an order without creating an account?", r"\b(?:guest checkout|checkout as a guest|without an account|must (?:sign in|log in|create an account))\b"),
    ("Admin dashboard", "admin_access", 4, "Who needs access to the admin area, and should different staff be able to do different things?", r"\b(?:admin roles|staff permissions|only (?:i|the owner) (?:will |can )?(?:use|access))\b"),
    ("Live order tracking", "tracking_updates", 4, "Who updates the order status: your staff, the delivery company, or both?", r"\b(?:staff (?:will )?update|courier integration|carrier integration|automatic tracking updates)\b"),
    ("Notifications", "notification_channels", 4, "How should people receive updates: by email, text message, or somewhere else?", r"\b(?:email notifications?|text (?:message|alert)s?|sms|push notifications?|whatsapp)\b"),
    ("Notifications", "notification_events", 3, "What should happen before we send each message?", r"\b(?:notify|send (?:an? )?(?:email|message))\b[^.\n]{0,60}\b(?:shipped|delivered|paid)\b"),
    ("Mobile support", "mobile_testing", 3, "Which phones and browsers should we test before launch?", r"\b(?:iphone|android|mobile safari)\b"),
)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def generate(extraction: Extraction, source: str = "") -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()

    for f in extraction.findings:
        if f.category not in {"unclear", "missing"}:
            continue
        text = ""
        priority = f.priority or 3

        if f.category == "missing":
            lib = MISSING_LIBRARY.get(f.field)
            text = TEMPLATES.get(f.field, lib[0] if lib else f"What would you like us to do about {f.title.lower()}?")
            if lib:
                priority = lib[1]
        elif f.title.startswith("Conflicting"):
            text = ("The request contains conflicting " + ("budget amounts" if f.field == "budget" else "delivery dates") + ". Which one should we use?")
            priority = 5
        elif not f.title.startswith("Vague term:"):
            if f.field == "feature":
                text = f'Should we build “{f.title}” now, save it for later, or leave it out?'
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

    confirmed = {f.title: f for f in extraction.findings if f.category == "confirmed" and f.quote}
    if ("Order placement" in confirmed and not any(
        f.field == "order_payment_method" and f.category == "confirmed" for f in extraction.findings
    )):
        payment_exclusion = next(
            (f for f in extraction.findings if f.title == "Online payments" and f.category == "excluded"), None,
        )
        if payment_exclusion:
            out.append({
                "text": "How should customers pay for their orders, for example by cash on delivery?",
                "field": "order_payment_method",
                "priority": 5,
                "requirement_title": payment_exclusion.title,
                "requirement_quote": payment_exclusion.quote,
            })
    for title, field, priority, question, answered_pattern in FEATURE_QUESTIONS:
        finding = confirmed.get(title)
        if finding and not re.search(answered_pattern, source, re.I):
            out.append({
                "text": question,
                "field": field,
                "priority": priority,
                "requirement_title": finding.title,
                "requirement_quote": finding.quote,
                "feature_detail": True,
            })

    out.sort(key=lambda q: (-q["priority"], q["text"]))
    return out[:MAX_QUESTIONS]


def source_requirement(spec: dict, requirements: list):
    """Prefer the exact originating finding, or a uniquely overlapping source quote."""
    quote = spec.get("requirement_quote")
    if not quote:
        return None
    for req in requirements:
        if req.title == spec.get("requirement_title") and req.quote == quote:
            return req
    same_field = [
        req for req in requirements
        if req.quote and req.category != "excluded"
        and (req.quote == quote or req.quote in quote or quote in req.quote)
    ]
    exact_field = [req for req in same_field if req.field == spec.get("field")]
    matches = exact_field or same_field
    return matches[0] if len(matches) == 1 else None


def _plain_question(text: str) -> bool:
    return text.endswith("?") and not re.search(
        r"\b(?:definition of done|acceptance criteria|stakeholders?|deliverable acceptance)\b", text, re.I
    )


_PAGE_ANSWER_RE = re.compile(
    r"\b(?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s*[- ]?"
    r"(?:pages?|screens?|templates?)\b",
    re.I,
)


def _evidence_supports_answer(field: str, question_text: str, quote: str) -> bool:
    """Validate an AI 'already answered' decision without over-rejecting facts."""
    if field == "page_count":
        # An explicit count or a named page list answers a page question even
        # when the candidate wording adds words such as "required" or "total".
        return bool(_PAGE_ANSWER_RE.search(quote)) or bool(
            re.search(r"\b(?:home|about|contact|services?|products?)\b", quote, re.I)
            and re.search(r"\bpages?\b", quote, re.I)
        )
    return supports_claim(field, field, question_text, quote)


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
    """Batch-review candidate clarification questions with AI and validate every decision in code.

    Supports both dict (`{"reviews": ..., "added_questions": ...}`) and legacy list
    responses from `ai.review_questions`. Never drops protected unresolved questions
    without valid source evidence. On AI failure or invalid output, keeps the
    deterministic candidates as-is.
    """
    diag: dict = {
        "review_status": "skipped",
        "kept": len(candidates),
        "dropped": 0,
        "rewritten": 0,
        "added": 0,
        "details": [],
    }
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
        raw = ai.review_questions(tagged, client_text, context=context)
    except Exception:
        diag["review_status"] = "fallback"
        return candidates, diag

    if isinstance(raw, list):
        raw_reviews = raw
        raw_added: list[dict] = []
    elif isinstance(raw, dict) and isinstance(raw.get("reviews"), list):
        raw_reviews = raw["reviews"]
        raw_added = raw.get("added_questions") if isinstance(raw.get("added_questions"), list) else []
    else:
        diag["review_status"] = "fallback"
        return candidates, diag

    evidence_haystack = client_text + ("\n" + context if context.strip() else "")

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
        reason = _clean(str(rev.get("reason", "") or ""))[:240]

        if decision == "duplicate":
            dup_of = str(rev.get("duplicate_of", "") or "").strip()
            if dup_of in by_id and dup_of != cid and dup_of not in dropped_ids:
                dropped_ids.add(cid)
                diag["dropped"] += 1
                diag["details"].append({"id": cid, "decision": "duplicate", "duplicate_of": dup_of, "reason": reason})
                continue
            decision = "keep"

        if decision in {"already_answered", "not_applicable"}:
            chk = validate_quote(evidence_haystack, ev_quote)
            if not chk.ok:
                decision = "keep"
            elif decision == "not_applicable" and field in PROTECTED_FIELDS:
                if classify_modifier(evidence_haystack, chk.start, chk.end) != "negated":
                    decision = "keep"
            elif decision == "already_answered":
                q_text = cand.get("text", "")
                matched_quote = evidence_haystack[chk.start:chk.end]
                if not _evidence_supports_answer(field, q_text, matched_quote):
                    decision = "keep"

            if decision in {"already_answered", "not_applicable"}:
                dropped_ids.add(cid)
                diag["dropped"] += 1
                diag["details"].append({
                    "id": cid, "decision": decision, "reason": reason,
                    "evidence_quote": evidence_haystack[chk.start:chk.end],
                })
                continue

        updated = dict(cand)
        updated["priority"] = prio
        if decision == "rewrite":
            new_text = _clean(str(rev.get("rewritten_text", "") or ""))
            if 8 <= len(new_text) <= 400 and _plain_question(new_text):
                updated["text"] = new_text
                diag["rewritten"] += 1
                diag["details"].append({"id": cid, "decision": "rewrite", "priority": prio, "reason": reason})
            else:
                decision = "keep"
        if decision == "keep":
            diag["details"].append({"id": cid, "decision": "keep", "priority": prio, "reason": reason})
        kept.append(updated)

    # Validate AI-added grounded questions.
    seen_texts = {_clean(q.get("text", "")).lower() for q in kept}
    added_count = 0
    for item in raw_added:
        if added_count >= 6 or len(kept) >= MAX_QUESTIONS:
            break
        if not isinstance(item, dict):
            continue
        q_text = _clean(str(item.get("text", "") or ""))
        if not (10 <= len(q_text) <= 400 and _plain_question(q_text)):
            continue
        if q_text.lower() in seen_texts:
            continue
        ev_quote = str(item.get("evidence_quote", "") or "").strip()
        chk = validate_quote(client_text, ev_quote)
        if not chk.ok:
            continue
        field = _clean(str(item.get("field", "scope") or "scope")).lower().replace(" ", "_")[:48]
        # Map synonymous AI-added fields to the canonical decision field so a
        # project-specific AI question replaces a generic candidate on the same gap.
        topic_alias = {
            "content_source": "content_ownership",
            "content": "content_ownership",
            "assets": "content_ownership",
            "photos": "content_ownership",
            "acceptance_demo": "acceptance_criteria",
            "sign_off": "acceptance_criteria",
        }.get(field, field)
        try:
            prio = max(1, min(5, int(item.get("priority", 4))))
        except (TypeError, ValueError):
            prio = 4
        if topic_alias in {"content_ownership", "acceptance_criteria"}:
            existing_idx = next((i for i, q in enumerate(kept) if q.get("field") == topic_alias), None)
            if existing_idx is not None:
                kept[existing_idx] = {
                    **kept[existing_idx],
                    "text": q_text,
                    "priority": max(int(kept[existing_idx].get("priority", 3)), prio),
                    "requirement_title": _clean(str(item.get("reason", "") or ""))[:120],
                    "requirement_quote": client_text[chk.start:chk.end],
                }
                seen_texts.add(q_text.lower())
                diag["rewritten"] += 1
                continue
        kept.append({
            "text": q_text,
            "field": topic_alias or "scope",
            "priority": prio,
            "requirement_title": _clean(str(item.get("reason", "") or ""))[:120],
            "requirement_quote": client_text[chk.start:chk.end],
        })
        seen_texts.add(q_text.lower())
        added_count += 1
        diag["added"] += 1
        diag["details"].append({
            "id": f"ADD{added_count}", "decision": "added", "priority": prio,
            "reason": _clean(str(item.get("reason", "") or ""))[:240],
            "evidence_quote": client_text[chk.start:chk.end],
        })

    kept.sort(key=lambda q: (-int(q.get("priority", 3)), q.get("text", "")))
    diag["review_status"] = "ok"
    diag["kept"] = len(kept)
    return kept, diag


def match_reply_answers(open_questions: list[dict], reply_text: str, context: str = "") -> dict[str, tuple[str, str]]:
    """Use batched AI review to match a follow-up reply to still-open questions.

    Returns {question_id: (answer_summary, exact_quote_from_reply)} only when
    `evidence_quote` is an exact substring of `reply_text` and supports the question.
    """
    if not open_questions or not reply_text.strip() or not ai.is_configured():
        return {}
    tagged = [
        {
            "id": str(q["id"]),
            "field": q.get("field", "general"),
            "text": q.get("text", ""),
            "default_priority": int(q.get("priority", 3)),
            "status": "open",
        }
        for q in open_questions
    ]
    try:
        raw = ai.review_questions(
            tagged, reply_text, context=context, feature_key="client_response_matching",
        )
    except Exception:
        return {}
    reviews = raw if isinstance(raw, list) else (raw.get("reviews", []) if isinstance(raw, dict) else [])
    by_id = {str(q["id"]): q for q in open_questions}
    matched: dict[str, tuple[str, str]] = {}
    for rev in reviews:
        if not isinstance(rev, dict):
            continue
        qid = str(rev.get("id", "")).strip()
        if qid not in by_id:
            continue
        if str(rev.get("decision", "")).strip().lower() != "already_answered":
            continue
        ev_quote = str(rev.get("evidence_quote", "") or "").strip()
        chk = validate_quote(reply_text, ev_quote)
        if not chk.ok:
            continue
        exact_q = reply_text[chk.start:chk.end]
        reason = _clean(str(rev.get("reason", "") or ""))[:300]
        matched[qid] = (exact_q if len(exact_q) <= 220 else (reason or exact_q[:220]), exact_q)
    return matched
