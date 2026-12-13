"""Standalone request-intake pipeline.

This is the first pipeline in the request-analysis chain. It runs to completion
and returns a verdict before the orchestrator starts; a rejection stops the chain
so the parallel agent stages never see text that is not project work.

The classifier is a separate GenAI call with its own schema and prompt. It is not
an orchestrator agent because it gates the orchestrator rather than running
inside it.
"""
from __future__ import annotations

from app.agents.prompts import get_prompt, system_prompt_for
from app.config import settings
from app.services import ai
from app.services.input_guard import mask_directives
from app.services.intake import (
    INSUFFICIENT,
    INVALID,
    IntakeAssessment,
    RequestRejected,
    assess,
    normalise_model_result,
)

INTAKE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "classification": {"type": "STRING", "enum": ["valid", "insufficient", "invalid"]},
        "reason": {"type": "STRING"},
        "suggestion": {"type": "STRING"},
    },
    "required": ["classification", "reason", "suggestion"],
}


def classify_request(text: str) -> dict:
    """GenAI intake call: valid, insufficient or invalid project work."""
    if len(text) > settings.max_ai_input_chars:
        text = text[: settings.max_ai_input_chars]
    return ai._call_provider(
        system_prompt_for("request_intake_validation"),
        "Classify this message for project-request intake.\n\n<message>\n" + text + "\n</message>",
        "request_intake",
        INTAKE_SCHEMA,
        max_tokens=300,
    )


class IntakePipeline:
    """Serial gate that runs before the parallel orchestrator stages."""

    name = "RequestIntakePipeline"
    role = "Classifies the pasted message before any extraction or pricing starts"

    def run(self, text: str, *, use_ai: bool = True) -> tuple[IntakeAssessment, dict]:
        ai.require_ai()
        source = mask_directives(text)
        meta = {
            "engine": "deterministic",
            "model": "deterministic-intake",
            "fallback_used": False,
            "fallback_reason": "",
        }

        # Empty input never needs a model call; reject it deterministically.
        if not source.strip():
            return assess(source), meta

        # When AI is available it is the primary classifier for every request.
        # Deterministic rules are the primary path only when AI is not present,
        # and the honest fallback when a configured provider fails.
        if use_ai and ai.is_configured():
            try:
                assessment = normalise_model_result(classify_request(source))
                meta["engine"] = "ai"
                meta["model"] = ai.model_name(review=True)
                return assessment, meta
            except (ai.AIUnavailable, ValueError, TypeError) as exc:
                if settings.ai_required:
                    raise ai.AIUnavailable("AI intake could not complete.") from None
                # A provider failure must not turn a plausible request away.
                meta["fallback_used"] = True
                meta["fallback_reason"] = str(exc)[:200]
                return assess(source), meta

        return assess(source), meta

    def check(self, text: str, *, use_ai: bool = True) -> IntakeAssessment:
        """Run the gate and raise RequestRejected when the text is unusable."""
        assessment, meta = self.run(text, use_ai=use_ai)
        if assessment.status in {INSUFFICIENT, INVALID}:
            raise RequestRejected(assessment.status, assessment.reason, assessment.suggestion)
        return assessment

    def summary(self) -> str:
        return get_prompt("request_intake_validation").summary()


intake_pipeline = IntakePipeline()
