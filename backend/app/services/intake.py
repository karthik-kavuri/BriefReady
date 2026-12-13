"""Request-intake classification.

The gate only rejects text that is clearly not a project request. Ambiguous text
is left to the model-backed intake agent, and when that signal is unavailable the
request is allowed through. False rejections are worse than analysing a vague
request, so every uncertain branch stays permissive.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

VALID = "valid"
INSUFFICIENT = "insufficient"
INVALID = "invalid"
_CLASSIFICATIONS = {VALID, INSUFFICIENT, INVALID}

DEFAULT_SUGGESTION = (
    "Describe what you want built or changed, who it is for, and any budget, "
    "deadline or must-have features."
)
INVALID_REASON = "This looks like a greeting or unrelated message, not a project request."
INSUFFICIENT_REASON = "This does not describe project work that can be analysed yet."

_WORD = re.compile(r"[a-z0-9]+")

# Greetings, fillers and conversational glue. A message made only of these
# words carries no work item.
_CONVERSATIONAL = {
    "a", "about", "afternoon", "all", "am", "and", "any", "are", "as", "at",
    "be", "been", "but", "by", "can", "cheers", "could", "do", "does", "evening",
    "for", "from", "good", "great", "hello", "hey", "hi", "hope", "how", "i", "if",
    "in", "is", "it", "its", "just", "know", "let", "like", "me", "morning", "my",
    "no", "not", "now", "of", "ok", "okay", "on", "or", "please", "right", "s",
    "so", "some", "sure", "thank", "thanks", "that", "the", "then", "there",
    "things", "this", "to", "today", "up", "was", "we", "well", "what", "whats",
    "when", "where", "which", "who", "why", "will", "with", "would", "yes", "you",
    "your",
}

# Words that signal concrete digital/project work. Deliberately broad enough to
# cover terse requests such as "online store" while excluding generic verbs like
# "make" or "need".
_WORK_TERMS = {
    "ai", "analytics", "android", "animation", "api", "app", "application",
    "audio", "automation", "backend", "blog", "booking", "brand", "branding",
    "build", "catalog", "catalogue", "chatbot", "checkout", "cloud", "cms",
    "commerce", "content", "copywriting", "crm", "dashboard", "database",
    "deadline", "deliver", "delivery", "design", "develop", "digital",
    "directory", "domain", "due", "ecommerce", "editing", "elementor", "erp",
    "figma", "frontend", "game", "homepage", "hosting", "identity",
    "illustration", "implement", "integration", "inventory", "ios", "landing",
    "launch", "listing", "logo", "marketplace", "membership", "menu", "migrate",
    "mobile", "mvp", "online", "page", "payment", "photography", "platform",
    "podcast", "portal", "portfolio", "python", "react", "rebuild", "redesign",
    "reservation", "saas", "seo", "shop", "shopify", "site", "software",
    "squarespace", "store", "subscription", "system", "tool", "translate",
    "translation", "ui", "ux", "video", "voiceover", "web", "webflow",
    "website", "wix", "woocommerce", "wordpress", "writing",
}


@dataclass(frozen=True)
class IntakeAssessment:
    status: str
    reason: str = ""
    suggestion: str = ""
    confidence: str = "high"  # "high" | "uncertain"


class RequestRejected(ValueError):
    """Raised when text is not analysable as a project request."""

    def __init__(self, classification: str, reason: str = "", suggestion: str = ""):
        self.classification = classification if classification in _CLASSIFICATIONS else INVALID
        self.reason = (reason or _default_reason(self.classification)).strip()[:300]
        self.suggestion = (suggestion or DEFAULT_SUGGESTION).strip()[:300]
        super().__init__(f"{self.reason} {self.suggestion}".strip())


def _default_reason(classification: str) -> str:
    return INSUFFICIENT_REASON if classification == INSUFFICIENT else INVALID_REASON


def _clean(value: object, limit: int = 300) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def normalise_model_result(result: dict) -> IntakeAssessment:
    """Validate a model classification; raise ValueError when it is unusable."""
    if not isinstance(result, dict):
        raise ValueError("Intake review returned an unexpected shape")
    classification = _clean(result.get("classification"), 32).lower()
    if classification not in _CLASSIFICATIONS:
        raise ValueError("Intake review returned an unknown classification")
    if classification == VALID:
        return IntakeAssessment(VALID)
    return IntakeAssessment(
        classification,
        _clean(result.get("reason")) or _default_reason(classification),
        _clean(result.get("suggestion")) or DEFAULT_SUGGESTION,
        confidence="high",
    )


def assess(text: str) -> IntakeAssessment:
    """Classify clearly invalid text; mark everything ambiguous as uncertain."""
    raw = (text or "").strip()
    if not raw:
        return IntakeAssessment(INVALID, INVALID_REASON, DEFAULT_SUGGESTION)

    lower = raw.lower()
    words = _WORD.findall(lower)
    if not words:
        return IntakeAssessment(
            INVALID,
            "This message contains no words to analyse.",
            DEFAULT_SUGGESTION,
        )
    if len(raw) < 4:
        return IntakeAssessment(INVALID, INVALID_REASON, DEFAULT_SUGGESTION)

    conversational = sum(1 for word in words if word in _CONVERSATIONAL)
    if len(words) <= 6 and conversational == len(words):
        return IntakeAssessment(INVALID, INVALID_REASON, DEFAULT_SUGGESTION)

    if any(term in _WORK_TERMS for term in words):
        return IntakeAssessment(VALID)

    # Longer social messages ("hello, how are you today…") are greetings too,
    # even when they contain a few ordinary non-filler words. Anything with
    # project vocabulary already returned valid above.
    if len(words) >= 3 and conversational / len(words) >= 0.9:
        return IntakeAssessment(INVALID, INVALID_REASON, DEFAULT_SUGGESTION)

    # Short text with no sign of project work cannot be analysed, but keep the
    # wording soft: the client may simply need to add detail.
    if len(words) <= 7:
        return IntakeAssessment(INSUFFICIENT, INSUFFICIENT_REASON, DEFAULT_SUGGESTION)

    # Longer prose may describe work without common project vocabulary. Let the
    # model-backed agent decide; the provisional status stays permissive.
    return IntakeAssessment(VALID, confidence="uncertain")
