"""Structured decisions for messages entered on the clarification page."""
from typing import Literal

from pydantic import BaseModel, Field

from app.services.evidence import validate_quote
from app.services.input_guard import mask_directives


class ClarificationDecision(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    decision: Literal['already_answered', 'declined', 'keep']
    answer: str = Field(default='', max_length=2000)
    evidence_quote: str = Field(default='', max_length=8000)


class ClarificationDecisions(BaseModel):
    reviews: list[ClarificationDecision] = Field(default_factory=list, max_length=100)


def validate_decisions(raw, questions: list[dict], message: str) -> dict[str, tuple[str, str, str]]:
    """Reject invalid targets, contradictory votes and unsupported source quotes."""
    decisions = ClarificationDecisions.model_validate({'reviews': raw}).reviews
    known = {str(question['id']) for question in questions}
    grouped: dict[str, list[ClarificationDecision]] = {}
    for decision in decisions:
        grouped.setdefault(decision.id, []).append(decision)
    accepted = {}
    for question_id, votes in grouped.items():
        if question_id not in known or len(votes) != 1:
            continue
        vote = votes[0]
        if vote.decision == 'keep':
            continue
        evidence = validate_quote(message, vote.evidence_quote)
        if not evidence.ok:
            continue
        quote = message[evidence.start:evidence.end]
        answer = ' '.join(vote.answer.split())
        if not answer or mask_directives(answer) != answer:
            answer = quote
        accepted[question_id] = (
            'declined' if vote.decision == 'declined' else 'answered', answer[:300], quote,
        )
    return accepted
