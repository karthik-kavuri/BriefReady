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
    r"|optional|optionally|not sure|thinking about|would like|nice to have|would be (?:good|great)"
    r"|eventually|tbd|to be decided)\b",
    re.I,
)
UNCERTAIN = re.compile(
    r"\b(probably|roughly|around|approximately|about|i think|i guess|not sure|flexible|something like)\b",
    re.I,
)
CONDITION_IF = re.compile(r"\bif\b[^.]{0,80}\b(then|we|you|i)\b", re.I)
# A bare "no" negates a noun phrase ("No online payments", "with no hosting"),
# but quantity phrases ("no more than 5 pages") must stay plain.
BARE_NO = re.compile(
    r"(?:^\s*|[,;:]\s*|\b(?:and|but|with|without|of|for)\s+)no\s+"
    r"(?!more\s+than|fewer\s+than|less\s+than)",
    re.I,
)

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


def validate_quote(source: str, quote: str, start: int | None = None) -> QuoteCheck:
    """Return the authoritative span for a quote, or a rejection reason."""
    if not quote or not quote.strip():
        return QuoteCheck(False, -1, -1, "empty quote")
    if is_trivial(quote):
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


def classify_modifier(text: str, start: int, end: int) -> str:
    """Return 'negated' | 'conditional' | 'uncertain' | 'plain' for a span.

    Everything is evaluated inside the containing sentence, so a condition in
    one sentence cannot leak into the next one.
    """
    s_start, s_end = _sentence_bounds(text, start, end)
    before = text[s_start:start]
    after = text[end:s_end]
    sentence = text[s_start:s_end]

    # Negation attached before the span ("we do not need Google login").
    cut = max(before.rfind(","), before.rfind(" but "), before.rfind(" and "))
    clause_before = before[cut + 1:] if cut >= 0 else before
    if NEGATION.search(clause_before) or BARE_NO.search(clause_before):
        return "negated"

    # Negation attached after it ("the dashboard is not needed").
    if re.match(r"^[\s,]*(?:is|are|was|were|will be|would be|can be)?\s*(?:not|never|no longer)\b",
                after, re.I):
        return "negated"

    if CONDITIONAL.search(sentence) or CONDITION_IF.search(sentence):
        return "conditional"
    if UNCERTAIN.search(sentence):
        return "uncertain"
    return "plain"
