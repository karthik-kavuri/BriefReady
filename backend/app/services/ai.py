"""Structured-output clients for Gemini and Adaption.

The provider interprets client requests. The backend validates evidence and
applies workspace rules before writing any state.
"""
from __future__ import annotations

import json
import logging
import time
from contextlib import contextmanager
from contextvars import ContextVar

import httpx

from app.config import settings
from app.agents.prompts import system_prompt_for

log = logging.getLogger("briefready.ai")

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

SYSTEM_INSTRUCTION = system_prompt_for("confirmed_requirements")


RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "requirements": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "title": {"type": "STRING"},
                    "field": {"type": "STRING"},
                    "category": {"type": "STRING", "enum": ["confirmed", "unclear", "excluded"]},
                    "value": {"type": "STRING"},
                    "quote": {"type": "STRING"},
                    "explanation": {"type": "STRING"},
                    "intent": {"type": "STRING", "enum": ["include", "exclude", "defer", "conditional", "replace", "unclear"]},
                    "phase": {"type": "STRING"},
                    "condition": {"type": "STRING"},
                    "target_id": {"type": "STRING"},
                },
                "required": ["title", "field", "category", "value", "quote", "explanation", "intent", "phase", "condition"],
            },
        },
        "question_updates": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "question_id": {"type": "STRING"},
                    "status": {"type": "STRING", "enum": ["answered", "declined", "unclear"]},
                    "answer": {"type": "STRING"},
                    "quote": {"type": "STRING"},
                },
                "required": ["question_id", "status", "answer", "quote"],
            },
        },
    },
    "required": ["requirements"],
}


class AIUnavailable(RuntimeError):
    def __init__(self, message: str, *, retry_with_model: bool = False):
        super().__init__(message)
        self.retry_with_model = retry_with_model


_extraction_model = ContextVar("adaption_extraction_model", default="")
_telemetry_ctx: ContextVar[dict | None] = ContextVar("ai_telemetry_ctx", default=None)


@contextmanager
def track_ai_telemetry():
    """Collect per-stage model usage and fallback events for the current run."""
    state = {"stage_models": {}, "fallback_events": [], "provider_calls": 0}
    token = _telemetry_ctx.set(state)
    try:
        yield state
    finally:
        _telemetry_ctx.reset(token)


def _record_stage(stage: str, model: str, *, fallback_from: str = "", reason: str = "") -> None:
    state = _telemetry_ctx.get()
    if state is None:
        return
    state["stage_models"][stage] = model
    if fallback_from:
        state["fallback_events"].append({
            "stage": stage,
            "primary_model": fallback_from,
            "fallback_model": model,
            "reason": reason,
        })


def require_ai():
    if settings.ai_required and not is_configured():
        raise AIUnavailable("AI is unavailable. Please try again shortly.")


def is_configured() -> bool:
    key = settings.adaption_api_key if settings.ai_provider == "adaption" else settings.gemini_api_key
    return bool(key) and settings.ai_enabled


def review_for_sharing(kind: str, text: str, source: dict) -> dict:
    schema = {
        "type": "OBJECT",
        "properties": {
            "approved": {"type": "BOOLEAN"},
            "feedback": {"type": "STRING"},
        },
        "required": ["approved", "feedback"],
    }
    return _call_provider(
        system_prompt_for("brief_consistency_review"),
        json.dumps({"kind": kind, "outgoing_text": text, "project_record": source}, ensure_ascii=False),
        "sharing_review",
        schema,
        max_tokens=1200,
    )


ADAPTION_ENDPOINT = "https://api.prod.adaptionlabs.ai/api/v1/chat/completions"


def _json_schema(value):
    """Gemini uses uppercase type names; JSON Schema uses lowercase names."""
    if isinstance(value, dict):
        return {k: (v.lower() if k == "type" and isinstance(v, str) else _json_schema(v))
                for k, v in value.items()}
    if isinstance(value, list):
        return [_json_schema(v) for v in value]
    return value


def model_name(*, review: bool = False, stage: str = "") -> str:
    if settings.ai_provider != "adaption":
        return settings.gemini_model
    if stage == "sharing_review" and settings.adaption_sharing_review_model.strip():
        return settings.adaption_sharing_review_model.strip()
    if review and settings.adaption_review_model.strip():
        return settings.adaption_review_model.strip()
    return settings.adaption_model


from app.services.runtime_metrics import timed_provider


def _call_provider(system_prompt: str, user_prompt: str, schema_name: str, schema: dict, max_tokens: int | None = None) -> dict:
    """Route structured requests and use at most one model fallback per stage."""
    if not is_configured():
        raise AIUnavailable("AI is disabled or the selected provider key is not configured")
    override = _extraction_model.get()
    primary = model_name(review=schema_name != "requirements", stage=schema_name)
    if override or settings.ai_provider != "adaption":
        return _call_provider_once(system_prompt, user_prompt, schema_name, schema, max_tokens, model=override or primary)

    backup = settings.adaption_sharing_review_fallback_model.strip() if schema_name == "sharing_review" else None
    result, _, _ = _run_with_fallback(schema_name, primary,
        lambda: _call_provider_once(system_prompt, user_prompt, schema_name, schema, max_tokens,
                                    model=_extraction_model.get()),
        preferred_backup=backup,
    )
    return result


@timed_provider
def _call_provider_once(system_prompt: str, user_prompt: str, schema_name: str, schema: dict,
                        max_tokens: int | None = None, *, model: str) -> dict:
    telemetry = _telemetry_ctx.get()
    if telemetry is not None:
        telemetry["provider_calls"] += 1
    if settings.ai_provider == "adaption":
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_schema", "json_schema": {
                "name": schema_name, "schema": _json_schema(schema),
            }},
            "temperature": 0.15,
            "max_tokens": max_tokens or settings.adaption_max_output_tokens,
            "store": False,
        }
        if model in {"deepseek-v4-flash", "deepseek-v4.1-flash-1017", "glm-5.2", "glm-5.3-flash"}:
            payload["reasoning_effort"] = "low"
        timeout_seconds = settings.adaption_timeout_seconds
        if schema_name == "sharing_review":
            timeout_seconds = min(timeout_seconds, settings.adaption_sharing_review_timeout_seconds)
        timeout = httpx.Timeout(timeout_seconds, connect=min(10.0, timeout_seconds))
        try:
            with httpx.Client(timeout=timeout) as client:
                from app.services.provider_transport import post
                response = post(client, ADAPTION_ENDPOINT, headers={
                    "Authorization": "Bearer " + settings.adaption_api_key,
                }, json=payload)
        except httpx.TransportError as exc:
            raise AIUnavailable(
                "Adaption unreachable (" + type(exc).__name__ + ")",
                retry_with_model=isinstance(exc, httpx.ReadTimeout),
            ) from None
        if response.status_code == 429:
            raise AIUnavailable("Adaption rate or credit limit reached (429)")
        if response.status_code >= 400:
            raise AIUnavailable(f"Adaption request rejected ({response.status_code})",
                                retry_with_model=response.status_code >= 500)
        try:
            data = response.json()
            choice = data["choices"][0]
            if choice.get("finish_reason") == "length":
                raise AIUnavailable("Adaption output reached the token limit", retry_with_model=True)
            return json.loads(choice["message"]["content"])
        except (KeyError, IndexError, TypeError, ValueError):
            raise AIUnavailable("Adaption returned an unusable response", retry_with_model=True) from None

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.15,
            "responseMimeType": "application/json",
            "responseSchema": schema,
            "maxOutputTokens": max_tokens or 4096,
        },
    }
    last_error = "unknown error"
    for attempt in range(2):
        try:
            timeout = httpx.Timeout(settings.gemini_timeout_seconds, connect=10.0)
            with httpx.Client(timeout=timeout) as client:
                r = client.post(
                    ENDPOINT.format(model=model),
                    params={"key": settings.gemini_api_key},
                    json=payload,
                )
            if r.status_code == 429:
                last_error = "rate limited by the AI provider"
                if attempt == 0:
                    time.sleep(1)
                continue
            if r.status_code >= 500:
                last_error = f"AI provider error {r.status_code}"
                if attempt == 0:
                    time.sleep(1)
                continue
            if r.status_code >= 400:
                log.warning("gemini request rejected (%s)", r.status_code)
                raise AIUnavailable(f"AI request rejected ({r.status_code})")
            data = r.json()
            break
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_error = f"AI provider unreachable ({type(exc).__name__})"
            if attempt == 0:
                time.sleep(1)
            continue
    else:
        raise AIUnavailable(last_error)

    try:
        parts = data["candidates"][0]["content"]["parts"]
        raw = "".join(p.get("text", "") for p in parts)
        return json.loads(raw)
    except (KeyError, IndexError, json.JSONDecodeError) as exc:
        raise AIUnavailable("AI returned an unusable response") from exc


QUESTION_REVIEW_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "reviews": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "STRING"},
                    "decision": {"type": "STRING", "enum": ["keep", "rewrite", "duplicate", "already_answered", "not_applicable"]},
                    "priority": {"type": "INTEGER"},
                    "reason": {"type": "STRING"},
                    "rewritten_text": {"type": "STRING"},
                    "duplicate_of": {"type": "STRING"},
                    "evidence_quote": {"type": "STRING"},
                },
                "required": ["id", "decision", "priority", "reason"],
            },
        },
        "added_questions": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "text": {"type": "STRING"},
                    "field": {"type": "STRING"},
                    "priority": {"type": "INTEGER"},
                    "reason": {"type": "STRING"},
                    "evidence_quote": {"type": "STRING"},
                },
                "required": ["text", "field", "priority", "reason", "evidence_quote"],
            },
        },
    },
    "required": ["reviews"],
}


def _extract_bundle(text: str, context: str = "") -> dict:
    if len(text) > settings.max_ai_input_chars:
        text = text[: settings.max_ai_input_chars]
    user_prompt = "Analyse this client request and return the structured requirements.\n\n"
    if context.strip():
        user_prompt += "<context>\n" + context.strip()[:4500] + "\n</context>\n\n"
    user_prompt += "<request>\n" + text + "\n</request>"
    parsed = _call_provider(SYSTEM_INSTRUCTION, user_prompt, "requirements", RESPONSE_SCHEMA)
    items = parsed.get("requirements", [])
    if not isinstance(items, list):
        raise AIUnavailable("AI returned an unexpected shape")
    q_updates = parsed.get("question_updates", [])
    return {
        "requirements": [i for i in items if isinstance(i, dict)],
        "question_updates": [q for q in (q_updates if isinstance(q_updates, list) else []) if isinstance(q, dict)],
    }


def _extract_gemini(text: str, context: str = "") -> list[dict]:
    return _extract_bundle(text, context=context)["requirements"]


def _extract_adaption(text: str, context: str = "") -> list[dict]:
    return _extract_gemini(text, context=context)


def extract_requirements(text: str, context: str = "") -> list[dict]:
    """Return raw (unvalidated) items from the configured AI provider. Raises AIUnavailable."""
    if not is_configured():
        raise AIUnavailable("AI is disabled or the selected provider key is not configured")
    if settings.ai_provider == "adaption":
        return _extract_adaption(text, context=context) if context else _extract_adaption(text)
    return _extract_gemini(text, context=context) if context else _extract_gemini(text)


def _run_with_fallback(stage: str, primary: str, fn, *, preferred_backup: str | None = None):
    """Run an AI stage with its selected model and at most one eligible backup."""
    is_adaption = settings.ai_provider == "adaption"
    if is_adaption:
        primary = _extraction_model.get() or primary
    token = _extraction_model.set(primary) if is_adaption else None
    try:
        try:
            result = fn()
        except AIUnavailable as exc:
            backup = settings.adaption_fallback_model.strip()
            if not is_adaption or not exc.retry_with_model or not backup:
                raise
            if preferred_backup and preferred_backup != primary:
                backup = preferred_backup
            if backup == primary:
                raise
            log.warning("AI fallback triggered for stage=%s: primary=%s failed (%s); falling back to %s",
                        stage, primary, exc, backup)
            _extraction_model.set(backup)
            result = fn()
            _record_stage(stage, backup, fallback_from=primary, reason=str(exc))
            return result, backup, str(exc)
        _record_stage(stage, primary)
        return result, primary, ""
    finally:
        if token is not None:
            _extraction_model.reset(token)


def extract_with_backup(text: str, context: str = "") -> tuple[list[dict], str, str]:
    primary = model_name()
    return _run_with_fallback(
        "extraction",
        primary,
        lambda: extract_requirements(text, context=context) if context else extract_requirements(text),
    )


def extract_bundle_with_backup(text: str, context: str = "") -> tuple[dict, str, str]:
    """Single-call extraction returning requirements + question_updates."""
    if not is_configured():
        raise AIUnavailable("AI is disabled or the selected provider key is not configured")
    primary = model_name()
    return _run_with_fallback(
        "extraction",
        primary,
        lambda: _extract_bundle(text, context=context),
    )


FLAGGED_REVIEW_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "requirement_reviews": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "INTEGER"},
                    "approved": {"type": "BOOLEAN"},
                    "statement": {"type": "STRING"},
                    "question": {"type": "STRING"},
                },
                "required": ["id", "approved", "statement"],
            },
        },
        "question_reviews": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "STRING"},
                    "decision": {"type": "STRING", "enum": ["answered", "declined", "still_open"]},
                    "answer": {"type": "STRING"},
                    "quote": {"type": "STRING"},
                },
                "required": ["id", "decision", "answer", "quote"],
            },
        },
    },
    "required": ["requirement_reviews", "question_reviews"],
}


def review_flagged_items(
    flagged_requirements: list[dict],
    unmatched_questions: list[dict],
    source: str,
    context: str = "",
) -> dict:
    """Focused single-call review for only flagged requirements or unmatched questions."""
    if not flagged_requirements and not unmatched_questions:
        return {"requirement_reviews": [], "question_reviews": []}
    primary = model_name(review=True)
    payload = {
        "source_text": source[: settings.max_ai_input_chars],
        "context": context,
        "flagged_requirements": flagged_requirements,
        "unmatched_questions": unmatched_questions,
    }
    parsed, _, _ = _run_with_fallback(
        "flagged_review",
        primary,
        lambda: _call_provider(
            system_prompt_for("final_quality_review"),
            json.dumps(payload, ensure_ascii=False),
            "flagged_review",
            FLAGGED_REVIEW_SCHEMA,
            max_tokens=2500,
        ),
    )
    req_revs = parsed.get("requirement_reviews", []) if isinstance(parsed, dict) else []
    q_revs = parsed.get("question_reviews", []) if isinstance(parsed, dict) else []
    return {
        "requirement_reviews": [r for r in req_revs if isinstance(r, dict)],
        "question_reviews": [q for q in q_revs if isinstance(q, dict)],
    }


def review_unclear_requirements(candidates: list[dict], source: str, context: str = "") -> list[dict]:
    """Legacy single-feature review retained for compatibility and tests.

    The orchestrator's production second review uses ``review_flagged_items``
    with the ``final_quality_review`` prompt.
    """
    schema = {
        "type": "OBJECT",
        "properties": {"reviews": {"type": "ARRAY", "items": {
            "type": "OBJECT",
            "properties": {
                "id": {"type": "INTEGER"},
                "approved": {"type": "BOOLEAN"},
                "statement": {"type": "STRING"},
            },
            "required": ["id", "approved", "statement"],
        }}},
        "required": ["reviews"],
    }
    primary = model_name(review=True)
    parsed, _, _ = _run_with_fallback(
        "unclear_review",
        primary,
        lambda: _call_provider(
            system_prompt_for("unclear_requirements"),
            json.dumps({
                "client_message": source[:settings.max_ai_input_chars],
                "context": context,
                "candidates": candidates,
            }, ensure_ascii=False),
            "unclear_requirements_review",
            schema,
            max_tokens=3500,
        ),
    )
    reviews = parsed.get("reviews") if isinstance(parsed, dict) else None
    if not isinstance(reviews, list):
        raise AIUnavailable("AI returned an unexpected shape for requirement review")
    return reviews


def review_questions(
    candidates: list[dict],
    client_text: str,
    context: str = "",
    feature_key: str = "clarification_questions",
) -> dict:
    """Batch-review candidate clarification questions in one AI call. Raises AIUnavailable.

    ``feature_key`` selects the registry prompt so the same provider call can serve
    question review or reply matching with feature-specific instructions.
    """
    if not candidates:
        return {"reviews": [], "added_questions": []}
    user_prompt = (
        "Review these candidate clarification questions against the client text and project context.\n\n"
        "<client_text>\n" + client_text[: settings.max_ai_input_chars] + "\n</client_text>\n\n"
    )
    if context.strip():
        user_prompt += "<context>\n" + context.strip() + "\n</context>\n\n"
    user_prompt += "<candidates>\n" + json.dumps(candidates, ensure_ascii=False) + "\n</candidates>"
    schema = QUESTION_REVIEW_SCHEMA
    if feature_key == "client_response_matching":
        from app.agents.clarification_contracts import ClarificationDecisions
        schema = ClarificationDecisions.model_json_schema()
    primary = model_name(review=True)
    parsed, _, _ = _run_with_fallback(
        "question_review",
        primary,
        lambda: _call_provider(
            system_prompt_for(feature_key), user_prompt, "question_reviews",
            schema, max_tokens=4096,
        ),
    )
    reviews = parsed.get("reviews", [])
    added = parsed.get("added_questions", [])
    if not isinstance(reviews, list):
        raise AIUnavailable("AI returned an unexpected shape for question review")
    return {
        "reviews": [r for r in reviews if isinstance(r, dict)],
        "added_questions": [a for a in (added if isinstance(added, list) else []) if isinstance(a, dict)],
    }
