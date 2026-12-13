"""Deterministic evidence checks.

The LLM is never trusted to have quoted the source correctly. Every quote is
re-verified against the immutable request snapshot before it can be stored.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

NEGATION = re.compile(
    r"\b(do not|don't|does not|doesn't|did not|no need(?: for)?|not (?:need|require|want|necessary)"
    r"|without|exclude[sd]?|excluding|skip|never|no longer|won't|will not|isn't|aren't|not include[sd]?"
    r"|drop(?:ped)?|remove[sd]?|cancel(?:led)?|instead of)\b",
    re.I,
)
CONDITIONAL = re.compile(
    r"\b(might|may|could|possibly|maybe|perhaps|considering|at some point|later|in future|future"
    r"|optional|optionally|not sure|thinking about|would like|nice to have|nice-to-have"
    r"|would be (?:good|great|nice|helpful|ideal)|preferably|ideally|depending on"
    r"|if possible|if (?:the )?(?:budget|time|schedule|timeline) (?:permits?|allows?)"
    r"|if (?:needed|necessary|feasible|applicable)"
    r"|eventually|tbd|to be decided)\b",
    re.I,
)
UNCERTAIN = re.compile(
    r"\b(probably|roughly|around|approximately|about|i think|i guess|not sure|flexible|something like)\b",
    re.I,
)
CONDITION_IF = re.compile(
    r"\b(?:only\s+if|provided\s+(?:that\s+)?|assuming\s+|subject\s+to\s+|unless\s+"
    r"|if\s+(?:the|a|an|our|your|my|this|that|it|we|you|i|budget|time|photos?|content|client|team|all)\b"
    r"|if\b[^.]{0,80}\b(?:then|we|you|i)\b)",
    re.I,
)
# A bare "no" negates a noun phrase ("No online payments", "with no hosting"),
# but quantity phrases ("no more than 5 pages") must stay plain.
BARE_NO = re.compile(
    r"(?:^\s*|[,;:]\s*|\b(?:and|but|with|without|of|for)\s+)no\s+"
    r"(?!more\s+than|fewer\s+than|less\s+than)",
    re.I,
)

_ACTION = r"add|include|build|remove|drop|exclude|keep|leave|use|switch|replace|defer|postpone|move|enable|disable|need|want"
_SCOPE_BOUNDARY = re.compile(
    rf"[;]|,?\s*\b(?:but|though|however|whereas|although)\b\s*"
    rf"|(?:,\s*|\s+and\s+)(?=(?:(?:we|you|they|i)\s+(?:will\s+|should\s+|must\s+)?)?(?:{_ACTION})\b)"
    r"|,\s*(?=not\b)(?!not\s+only\b)",
    re.I,
)
_PHASE = re.compile(
    r"\b(?:(?:this|current|first|next|future|later)\s+phase|phase\s+(?:\d+|one|two|three|four|i{1,3}|iv)\b"
    r"|(?:this|next|current)\s+release|(?:a\s+)?future\s+release|later)\b", re.I,
)
_FUTURE_PHASE = re.compile(r"\b(?:next|future|later|phase\s+(?:[2-9]\d*|1\d+|two|three|four|ii|iii|iv)\b)", re.I)
_CONDITION_TAIL = re.compile(r"\b(?:(?:only\s+)?if|unless|provided(?:\s+that)?|assuming|subject to|depending on)\b", re.I)
_HISTORY = re.compile(
    r"\b(?:(?:we|they|i|have|has|had|we['’]ve|i['’]ve)\s+(?:previously\s+)?used|used\s+to\s+use|previously|in the past)\b",
    re.I,
)


@dataclass(frozen=True)
class ScopeIntent:
    action: str
    quote: str
    start: int
    end: int
    phase: str = ""
    condition: str = ""

    @property
    def category(self) -> str:
        if self.action == "exclude":
            return "excluded"
        if self.action in {"include", "replace"}:
            return "confirmed"
        return "unclear"


def scope_intent(text: str, start: int, end: int, *, provider: bool = False) -> ScopeIntent:
    """Read the controlling clause for one reference, including a shared trailing qualifier."""
    left, right = _sentence_bounds(text, start, end)
    sentence = text[left:right]
    clause_left, clause_right = left, right
    for boundary in _SCOPE_BOUNDARY.finditer(sentence):
        if left + boundary.end() <= start:
            prefix = text[clause_left:left + boundary.start()].strip()
            if boundary.group().lstrip().startswith(",") and (
                _CONDITION_TAIL.match(prefix)
                or re.fullmatch(r"(?:in|for|during)\s+.+", prefix, re.I) and _PHASE.fullmatch(prefix.split(maxsplit=1)[1])
            ):
                continue
            clause_left = left + boundary.end()
        elif left + boundary.start() >= end:
            clause_right = left + boundary.start()
            break
    raw = text[clause_left:clause_right]
    quote = raw.strip(" ,\t\n\r")
    clause_left += len(raw) - len(raw.lstrip(" ,\t\n\r"))
    before, after = text[clause_left:start], text[end:clause_right]
    modifier = classify_modifier(quote, start - clause_left, end - clause_left)
    phase = _PHASE.search(quote)
    condition = _CONDITION_TAIL.search(quote)
    condition_text = ""
    if condition:
        condition_end = quote.find(",", condition.end(), max(condition.end(), start - clause_left))
        condition_text = quote[condition.start():condition_end if condition_end >= 0 else len(quote)].rstrip(".!?")
    exclusion = (
        modifier == "negated"
        or re.search(r"^\s*not\s+(?!only\b)", before, re.I)
        or NEGATION.search(before)
        or BARE_NO.search(before)
        or re.search(r"\b(?:should|must|will)\s+(?:have|use|take|accept|support)\s+no\s+$", before, re.I)
        or re.search(r"\b(?:out of (?:scope|(?:this|the current|the first|the next) (?:phase|release)|phase\s+\w+)|out|off the table)\s*[.!?]*\s*$", after, re.I)
    )
    replace = re.search(r"\b(?:replace|swap)\b.+?\b(?:with|for)\s+", before, re.I)
    replacing_old = re.search(r"\b(?:replace|swap)\b", before, re.I) and re.search(r"\b(?:with|for)\b", after, re.I)
    if condition:
        action = "conditional"
    elif exclusion or replacing_old:
        action = "exclude"
    elif _FUTURE_PHASE.search(quote) or re.search(r"\b(?:defer|postpone)\b", before, re.I):
        action = "defer"
    elif modifier == "conditional":
        action = "conditional"
    elif modifier == "uncertain":
        action = "unclear"
    elif _HISTORY.search(quote):
        action = "background"
    elif replace or re.search(r"\bswitch\s+to\s+", before, re.I):
        action = "replace"
    elif provider and not (
        re.search(r"\b(?:use|choose|integrate|enable|keep|support|add|set up|go with|prefer|using|via|with)\b|\b(?:gateway|provider|payments?)\s*:", before, re.I)
        or re.match(r"\s+for\s+(?:online\s+)?payments?\b", after, re.I)
    ):
        action = "background"
    elif re.fullmatch(r"[\s.!?]*", before + after):
        action = "background"
    else:
        action = "include"
    return ScopeIntent(action, quote, clause_left, clause_left + len(quote),
                       phase.group() if phase else "", condition_text)

# Words too generic to be evidence on their own.
STOP_FRAGMENT = re.compile(r"^(what|it|this|that|these|those|they|we|you|i|and|or|the|a|an)$", re.I)


@dataclass
class QuoteCheck:
    ok: bool
    start: int
    end: int
    reason: str = ""


def _collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _loose(text: str) -> str:
    """Normalise quotes so smart quotes / dashes from the model still match."""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u2014", "-").replace("\u2013", "-")
    return _collapse(text)


def is_trivial(quote: str) -> bool:
    q = _collapse(quote)
    if len(q) < 3:
        return True
    if len(q.split()) == 1 and len(q) < 6:
        return True
    return bool(STOP_FRAGMENT.match(q))


def validate_quote(source: str, quote: str, start: int | None = None, *, allow_short: bool = False) -> QuoteCheck:
    """Return the authoritative span for a quote, or a rejection reason."""
    if not quote or not quote.strip():
        return QuoteCheck(False, -1, -1, "empty quote")
    if is_trivial(quote) and not allow_short:
        return QuoteCheck(False, -1, -1, "quote is too generic to be evidence")

    # 1. Trust the offsets only if they still match exactly.
    if start is not None and start >= 0:
        if source[start:start + len(quote)] == quote:
            return QuoteCheck(True, start, start + len(quote))

    # 2. Otherwise locate the exact substring.
    idx = source.find(quote)
    if idx >= 0:
        return QuoteCheck(True, idx, idx + len(quote))

    # 3. Try a whitespace/typography-tolerant match, then recover real offsets.
    loose_source = _loose(source)
    loose_quote = _loose(quote)
    if loose_quote and loose_quote in loose_source:
        for m in re.finditer(re.escape(loose_quote.split(" ")[0]), loose_source):
            pass
        # Recover offsets by walking the original text with a whitespace-tolerant regex.
        pattern = re.escape(loose_quote).replace(r"\ ", r"\s+")
        m = re.search(pattern, source, re.I)
        if m:
            return QuoteCheck(True, m.start(), m.end())

    return QuoteCheck(False, -1, -1, "quote does not appear in the source text")


def clause_window(text: str, start: int, end: int, back: int = 90, fwd: int = 60) -> str:
    return text[max(0, start - back): min(len(text), end + fwd)]


def _sentence_bounds(text: str, start: int, end: int) -> tuple[int, int]:
    """Sentence window that contains the span (never crosses a terminator)."""
    # A quote may include its own sentence terminator. Search from that
    # terminator rather than after it, or the following sentence leaks in.
    boundary_end = end
    while boundary_end > start and text[boundary_end - 1] in ".!?\n \t\r":
        boundary_end -= 1
    left = max(text.rfind(".", 0, start), text.rfind("!", 0, start),
               text.rfind("?", 0, start), text.rfind("\n", 0, start))
    rights = [pos for pos in (text.find(".", boundary_end), text.find("!", boundary_end),
                              text.find("?", boundary_end), text.find("\n", boundary_end)) if pos != -1]
    return left + 1, (min(rights) + 1 if rights else len(text))


def _clause_bounds(text: str, s_start: int, s_end: int, start: int, end: int) -> tuple[int, int]:
    """Return the clause containing [start, end] inside [s_start, s_end]."""
    sentence = text[s_start:s_end]
    rel_start = max(0, start - s_start)
    rel_end = max(rel_start, end - s_start)
    split_re = re.compile(
        r"[;]|,\s*(?:and|but|though|although|however|whereas)?\s*|\b(?:but|though|although|however|whereas)\b",
        re.I,
    )
    c_start, c_end = 0, len(sentence)
    for m in split_re.finditer(sentence):
        if m.end() <= rel_start:
            c_start = m.end()
        elif m.start() >= rel_end:
            # Keep an immediately attached ", if ..." conditional tail with this clause.
            tail = sentence[m.end():]
            if re.match(r"^\s*if\b", tail, re.I):
                continue
            c_end = m.start()
            break
    return s_start + c_start, s_start + c_end


def classify_modifier(text: str, start: int, end: int) -> str:
    """Return 'negated' | 'conditional' | 'uncertain' | 'plain' for a span.

    Evaluated at the clause level inside the containing sentence so a condition
    in one clause cannot leak into an unrelated confirmed clause.
    """
    s_start, s_end = _sentence_bounds(text, start, end)
    c_start, c_end = _clause_bounds(text, s_start, s_end, start, end)
    before = text[s_start:start]
    after = text[end:s_end]
    clause = text[c_start:c_end]

    # Negation attached before the span ("we do not need Google login").
    cut = max(before.rfind(","), before.rfind(" but "), before.rfind(" and "))
    clause_before = before[cut + 1:] if cut >= 0 else before
    if NEGATION.search(clause_before) or BARE_NO.search(clause_before):
        return "negated"

    # Negation attached after it ("the dashboard is not needed").
    if re.match(r"^[\s,]*(?:is|are|was|were|will be|would be|can be)?\s*(?:not|never|no longer)\b",
                after, re.I):
        return "negated"

    if CONDITIONAL.search(clause) or CONDITION_IF.search(clause) or re.search(
        r"\b(?:(?:not (?:yet )?|(?:haven|hasn|hadn)['’]t (?:yet )?)(?:decided|ready|prepared|sure)|undecided|unprepared)\b",
        clause, re.I,
    ):
        return "conditional"
    if UNCERTAIN.search(clause):
        return "uncertain"
    return "plain"


_SEMANTIC_STOP = {
    "the", "a", "an", "and", "or", "for", "with", "without", "to", "of", "in", "on", "at", "by",
    "is", "are", "was", "were", "be", "will", "would", "can", "could", "should", "may", "might",
    "from", "as", "into", "that", "this", "it", "we", "i", "you", "they", "our", "my", "your",
    "required", "needed", "requested", "feature", "functionality", "capability", "module", "option",
    "support", "system", "platform", "solution", "service", "tool", "area", "flow", "vague", "term",
}

# Small equivalence sets: related capabilities are not interchangeable.
_SYNONYM_GROUPS: list[set[str]] = [
    {"ecommerce", "store", "shop", "webshop"},
    {"catalogue", "catalog", "browsing", "browse"},
    {"cart", "basket"}, {"payment", "payments", "pay", "paying"},
    {"login", "signin", "authentication", "auth"},
    {"signup", "register", "registration"},
    {"admin", "administrator", "backoffice"},
    {"booking", "reservation", "appointment"},
    {"submit", "submission", "submitted", "submitting"},
    {"place", "placement", "placed", "placing"},
    {"publish", "publishes", "publication", "published"},
    {"display", "displays", "show", "shows", "showing"},
    {"notification", "alert"}, {"tracking", "track"},
    {"photo", "picture", "image"}, {"supply", "supplies", "supplied", "provide", "provides", "provided", "send"},
    {"description", "copy", "text"}, {"host", "hosting"},
    {"deploy", "deployment"}, {"mobile", "phone", "smartphone"},
    {"search", "searchable", "lookup"}, {"quizzes", "quiz"},
    {"available", "have", "exists", "existing"},
    {"recognition", "recognize"}, {"predict", "predicts", "prediction", "predictive"},
    {"deadline", "launch", "date", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"},
]


def _tokens(s: str) -> set[str]:
    s = re.sub(r"\bML\b", "machine learning", s, flags=re.I)
    raw = re.findall(r"[a-z0-9]+", s.lower().replace("e-commerce", "ecommerce").replace("sign-in", "signin").replace("sign-up", "signup"))
    out: set[str] = set()
    for t in raw:
        if t in _SEMANTIC_STOP or (len(t) < 2 and not t.isdigit()):
            continue
        out.add(t)
        if len(t) > 4 and t.endswith("s") and not t.endswith("ss"):
            out.add(t[:-1])
    for word, numeral in {"one":"1", "two":"2", "three":"3", "four":"4", "five":"5", "six":"6", "seven":"7", "eight":"8", "nine":"9", "ten":"10"}.items():
        if word in out:
            out.add(numeral)
    return out


def supports_claim(title: str, field: str, value: str, quote: str) -> bool:
    """Check whether `quote` has genuine semantic overlap with the extracted claim."""
    q_tokens = _tokens(quote)
    if not q_tokens:
        return False

    claim_text = f"{title} {value}" if field != "feature" else title
    c_tokens = _tokens(claim_text)
    if not c_tokens:
        # Fallback if title only had stop words (e.g. "Website" / "Platform"): check raw words >= 4 chars.
        raw_claim = {w for w in re.findall(r"[a-z0-9]+", claim_text.lower()) if len(w) >= 4}
        raw_quote = set(re.findall(r"[a-z0-9]+", quote.lower()))
        return bool(raw_claim & raw_quote)

    # Distinctive claim words must be supported, rather than accepting one shared
    # generic word ("website") or a related capability ("store" -> "checkout").
    generic = {"website", "web", "online", "requested", "integration", "implementation",
               "user", "customer", "client", "builder", "project", "development", "build",
               "capability", "requirements", "requirement", "approved", "shopping", "field", "supporting"}
    core = c_tokens - generic
    if field != "feature":
        # Value is the factual payload. Titles are often descriptive labels.
        payload = _tokens(value) - generic - {"confirmed", "requested", "client", "builder"}
        core = payload or core
    if not core:
        return bool(c_tokens & q_tokens)

    def supported(token: str) -> bool:
        if token in q_tokens:
            return True
        if len(token) > 4 and token.endswith("s") and not token.endswith("ss") and token[:-1] in q_tokens:
            return True
        if any(token in group and q_tokens & group for group in _SYNONYM_GROUPS):
            return True
        # An online store may be described behaviorally, but does not imply a
        # checkout, payment provider, account system or inventory manager.
        if token in {"ecommerce", "store", "shop"}:
            return bool(q_tokens & {"product", "products"} and q_tokens & {"order", "orders", "sell", "selling"})
        if token == "undecided":
            return bool(re.search(r"\bnot (?:yet )?decided\b", quote, re.I))
        if token == "payment" and q_tokens & {"stripe", "razorpay", "paypal", "upi"}:
            return True
        if token in {"ownership", "content"} and q_tokens & {"provide", "supply", "write", "photos", "copy", "descriptions"}:
            return True
        return False

    return all(supported(token) for token in core)
