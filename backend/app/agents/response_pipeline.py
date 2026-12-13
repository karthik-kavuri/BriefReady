"""Serial GenAI decisions for client replies.

This pipeline runs before the reply orchestration stages. When a provider is
configured it decides, for every open clarification question, whether the new
client message answers it, declines it, or leaves it open. Those decisions are
the only ones applied to question status; deterministic field matching is used
only when AI is absent or the provider fails.

The decision is separate from question generation: the clarification agent
still owns follow-up candidates, while this pipeline owns the reply-to-question
mapping.
"""
from __future__ import annotations

from app.services import ai
from app.services.evidence import validate_quote
from app.services.input_guard import mask_directives


class ResponseDecisionPipeline:
    """Maps one client reply to the open questions it actually answers."""

    name = "ResponseDecisionPipeline"
    role = "Decides which open clarification questions the latest client reply answers"

    def decide(
        self,
        open_questions: list[dict],
        reply_text: str,
        context: str = "",
        *,
        use_ai: bool = True,
    ) -> tuple[dict[str, tuple[str, str, str]], dict]:
        meta = {
            "engine": "deterministic",
            "status": "skipped",
            "model": "",
            "decided": 0,
            "fallback_used": False,
            "fallback_reason": "",
        }
        if not open_questions or not reply_text.strip():
            return {}, meta
        if not use_ai or not ai.is_configured():
            return {}, meta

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
                tagged,
                reply_text,
                context=context,
                feature_key="client_response_matching",
            )
        except Exception as exc:  # noqa: BLE001 - provider failure keeps questions open
            meta["status"] = "fallback"
            meta["fallback_used"] = True
            meta["fallback_reason"] = str(exc)[:200]
            return {}, meta

        if isinstance(raw, list):
            reviews = raw
        elif isinstance(raw, dict) and isinstance(raw.get("reviews"), list):
            reviews = raw["reviews"]
        else:
            meta["status"] = "fallback"
            meta["fallback_used"] = True
            meta["fallback_reason"] = "Response matching returned no valid decisions."
            return {}, meta

        by_id = {str(q["id"]): q for q in open_questions}
        matches: dict[str, tuple[str, str, str]] = {}
        for review in reviews:
            if not isinstance(review, dict):
                continue
            qid = str(review.get("id", "")).strip()
            if qid not in by_id or qid in matches:
                continue
            decision = str(review.get("decision", "")).strip().lower()
            if decision not in {"answered", "already_answered", "declined"}:
                continue
            check = validate_quote(reply_text, str(review.get("evidence_quote", "") or "").strip())
            if not check.ok:
                continue
            exact = reply_text[check.start:check.end]
            answer = " ".join(str(review.get("answer", "") or "").split())[:300]
            if not answer or mask_directives(answer) != answer:
                answer = exact[:220]
            status = "declined" if decision == "declined" else "answered"
            matches[qid] = (status, answer, exact)

        meta["engine"] = "ai"
        meta["status"] = "ok"
        meta["model"] = ai.model_name(review=True)
        meta["decided"] = len(matches)
        return matches, meta


response_pipeline = ResponseDecisionPipeline()
