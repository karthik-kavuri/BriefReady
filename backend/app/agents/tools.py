"""Registered deterministic tools invoked by BriefReady agents."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from app.services import (
    evidence,
    knapsack,
    pricing,
    questions,
    rules,
)


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    description: str
    fn: Callable[..., Any]
    authoritative: bool = True


TOOL_REGISTRY: dict[str, RegisteredTool] = {
    "rules.extract": RegisteredTool(
        name="rules.extract",
        description="Deterministic regex/grammar requirement & constraint extraction.",
        fn=rules.extract,
    ),
    "evidence.validate_quote": RegisteredTool(
        name="evidence.validate_quote",
        description="Exact substring & character-offset verification in source text.",
        fn=evidence.validate_quote,
    ),
    "evidence.supports_claim": RegisteredTool(
        name="evidence.supports_claim",
        description="Deterministic semantic & lexical support check for claims.",
        fn=evidence.supports_claim,
    ),
    "pricing.hint_for": RegisteredTool(
        name="pricing.hint_for",
        description="Deterministic INR rate hints for standard project features.",
        fn=pricing.hint_for,
    ),
    "knapsack.optimize": RegisteredTool(
        name="knapsack.optimize",
        description="Exact 0/1 Knapsack DP optimizer over feature priorities and budget.",
        fn=knapsack.optimize,
    ),
    "questions.generate": RegisteredTool(
        name="questions.generate",
        description="Deterministic gap-based clarification question generator.",
        fn=questions.generate,
    ),
}


def invoke_tool(name: str, *args: Any, **kwargs: Any) -> Any:
    if name not in TOOL_REGISTRY:
        raise KeyError(f"Unregistered tool: {name}")
    return TOOL_REGISTRY[name].fn(*args, **kwargs)
