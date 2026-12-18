"""Pydantic request/response contracts."""
from __future__ import annotations

import re
import json
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.config import settings


class AIItem(BaseModel):
    """Structured output contract for the language model."""

    title: str = Field(min_length=1, max_length=120)
    field: str = Field(default="other", max_length=48)
    category: str = "confirmed"
    value: str = ""
    quote: str = ""
    explanation: str = ""
    intent: Literal["include", "exclude", "defer", "conditional", "replace", "unclear"] | None = None
    phase: str = ""
    condition: str = ""

    @field_validator("category")
    @classmethod
    def _cat(cls, v: str) -> str:
        v = (v or "").strip().lower()
        if v not in {"confirmed", "unclear", "excluded"}:
            raise ValueError("invalid category")
        return v


class ProjectCreate(BaseModel):
    currency: str = Field(default="INR", min_length=3, max_length=3)
    rate_per_inr: Decimal | None = Field(default=None, gt=0, le=10_000, max_digits=15, decimal_places=10)
    name: str = Field(default="", max_length=200)
    client_name: str = Field(default="", max_length=200)
    request_text: str = Field(default="", max_length=settings.max_request_chars)


class ProjectUpdate(BaseModel):
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    rate_per_inr: Decimal | None = Field(default=None, gt=0, le=10_000, max_digits=15, decimal_places=10)
    conversion_rate: Decimal | None = Field(default=None, gt=0, le=10_000_000, max_digits=18, decimal_places=10)
    status: Literal["draft", "analyzed", "clarifying", "priced", "approved"] | None = None
    name: str | None = Field(default=None, max_length=200)
    client_name: str | None = Field(default=None, max_length=200)
    client_budget_inr: Decimal | None = Field(default=None, ge=0, le=10_000_000)


class RequestIn(BaseModel):
    text: str = Field(min_length=1, max_length=settings.max_request_chars)

    @field_validator("text")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Request cannot be blank")
        return v.strip()


class ResponseIn(RequestIn):
    pass


class QuestionUpdate(BaseModel):
    text: str | None = Field(default=None, max_length=600)
    priority: int | None = Field(default=None, ge=1, le=5)
    dismissed: bool | None = None
    shared: bool | None = None
    answer: str | None = Field(default=None, max_length=2000)


class QuestionShare(BaseModel):
    question_ids: list[str] = Field(min_length=1, max_length=200)
    shared: bool = True
    member_ids: list[str] | None = Field(default=None, max_length=100)


class QuestionCreate(BaseModel):
    text: str = Field(min_length=3, max_length=600)
    field: str = Field(default="general", max_length=48)
    priority: int = Field(default=3, ge=1, le=5)


    @field_validator("text")
    @classmethod
    def _question_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Question cannot be blank")
        return value.strip()


class RequirementUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    value: str | None = Field(default=None, max_length=2000)
    category: str | None = None

    @field_validator("category")
    @classmethod
    def _cat(cls, v):
        if v is None:
            return v
        if v not in {"confirmed", "unclear", "missing", "excluded"}:
            raise ValueError("invalid category")
        return v


class PricingCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    price_inr: Decimal = Field(ge=0, le=10_000_000)
    essential: bool = True
    priority: int = Field(default=3, ge=1, le=5)
    description: str = Field(default="", max_length=600)


    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Feature name cannot be blank")
        return value.strip()


class PricingUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    price_inr: Decimal | None = Field(default=None, ge=0, le=10_000_000)
    essential: bool | None = None
    priority: int | None = Field(default=None, ge=1, le=5)
    included: bool | None = None
    description: str | None = Field(default=None, max_length=600)
    reason: str | None = Field(default=None, max_length=600)


class BudgetIn(BaseModel):
    budget_inr: Decimal | None = Field(default=None, ge=0, le=10_000_000)


class BriefUpdate(BaseModel):
    sections: dict = Field(max_length=40)
    edited_fields: list[str] = Field(default_factory=list, max_length=40)
    base_revision: str | None = Field(default=None, max_length=64)

    @field_validator("sections")
    @classmethod
    def _size(cls, value):
        if len(json.dumps(value, ensure_ascii=False)) > 100_000:
            raise ValueError("Brief content exceeds 100,000 characters")
        return value


class ApproveIn(BaseModel):
    note: str = Field(default="", max_length=500)


class ShareReviewIn(BaseModel):
    kind: Literal["brief", "checklist", "questions"]
    text: str = Field(min_length=1, max_length=100_000)
    version_id: str | None = Field(default=None, max_length=64)


class BriefHelperTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class BriefHelperIn(BaseModel):
    question: str = Field(min_length=1, max_length=1200)
    history: list[BriefHelperTurn] = Field(default_factory=list, max_length=6)

    @field_validator("question")
    @classmethod
    def _question_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Ask a question about the current brief.")
        return value.strip()


class ConflictResolveIn(BaseModel):
    choice: str

    @field_validator("choice")
    @classmethod
    def _choice(cls, v: str) -> str:
        if v not in {"keep_previous", "accept_new", "later"}:
            raise ValueError("choice must be keep_previous, accept_new or later")
        return v


class ScopeDecisionIn(BaseModel):
    decision: str

    @field_validator("decision")
    @classmethod
    def _d(cls, v: str) -> str:
        if v not in {"yes", "no", "later"}:
            raise ValueError("decision must be yes, no or later")
        return v


class SQLSearch(BaseModel):
    q: str = Field(default="", max_length=200)


class OptimizeApply(BaseModel):
    revision: str = Field(min_length=64, max_length=64)
