"""Typed agent contracts, scoped context builder, and real-time event broker."""
from __future__ import annotations

import queue
import threading
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    BriefVersion, ClientResponse, Conflict, Deliverable, PricingFeature, Project,
    Question, RequestSnapshot, Requirement, ScopeChange,
)


class AgentIntent(str, Enum):
    ANALYZE_REQUEST = "analyze_request"
    REANALYZE_REQUEST = "reanalyze_request"
    PROCESS_REPLY = "process_reply"
    OPTIMIZE_BUDGET = "optimize_budget"
    REFRESH_BRIEF = "refresh_brief"
    COMPARE_VERSIONS = "compare_versions"
    REVIEW_SHARE = "review_share"


class AgentStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    FALLBACK = "fallback"
    SKIPPED = "skipped"


class AgentContext(BaseModel):
    """Session-isolated, scoped project context passed to agents."""

    project_id: str
    session_id: str
    intent: AgentIntent
    user_input: str = ""
    origin: str = "paste"
    use_ai: bool = True

    original_request: str = ""
    confirmed_requirements: list[dict[str, Any]] = Field(default_factory=list)
    unclear_requirements: list[dict[str, Any]] = Field(default_factory=list)
    missing_decisions: list[dict[str, Any]] = Field(default_factory=list)
    excluded_requirements: list[dict[str, Any]] = Field(default_factory=list)
    previous_responses: list[dict[str, Any]] = Field(default_factory=list)
    clarification_history: list[dict[str, Any]] = Field(default_factory=list)
    pending_conflicts: list[dict[str, Any]] = Field(default_factory=list)
    scope_changes: list[dict[str, Any]] = Field(default_factory=list)
    budget_constraints: dict[str, Any] = Field(default_factory=dict)
    saved_brief_versions: list[dict[str, Any]] = Field(default_factory=list)
    current_brief: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)

    def open_questions(self) -> list[dict[str, Any]]:
        return [q for q in self.clarification_history if q.get("status") == "open" and not q.get("dismissed")]

    def to_prompt_context(self) -> str:
        """Compact, prompt-safe project context without sensitive or unrelated records."""
        lines: list[str] = []
        if self.original_request:
            lines.append("<original_brief>\n" + self.original_request[:1500] + "\n</original_brief>")
        active_items = (
            self.confirmed_requirements[:15]
            + self.unclear_requirements[:10]
            + self.excluded_requirements[:10]
        )
        if active_items:
            scope_lines = [
                f"- [{r['id']}] ({r['category']}) {r['field']}: {r['title']}"
                + (f" = {r['value']}" if r.get("value") else "")
                for r in active_items
            ]
            lines.append("<current_scope>\n" + "\n".join(scope_lines) + "\n</current_scope>")
        open_qs = self.open_questions()
        if open_qs:
            q_lines = [
                f"- question_id={q['id']} ({q['code']}, field={q['field']}): {q['text']}"
                for q in open_qs[:15]
            ]
            lines.append("<open_questions>\n" + "\n".join(q_lines) + "\n</open_questions>")
        if self.budget_constraints.get("client_budget_paise") is not None:
            inr = round(self.budget_constraints["client_budget_paise"] / 100, 2)
            lines.append(f"<budget_constraint>Client budget: INR {inr:g}</budget_constraint>")
        return "\n".join(lines)


class AgentResult(BaseModel):
    """Structured output returned by every specialized agent."""

    agent_name: str
    role: str = ""
    feature_key: str = ""
    execution_mode: str = "mode_a_independent"
    instruction_summary: str = ""
    status: AgentStatus = AgentStatus.COMPLETED
    model_used: str = ""
    fallback_used: bool = False
    fallback_reason: str = ""
    duration_ms: int = 0
    llm_calls: int = 0
    summary: str = ""
    findings: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    validation_passed: bool = True
    validation_notes: list[str] = Field(default_factory=list)
    conflicts: list[dict[str, Any]] = Field(default_factory=list)
    approvals_required: list[dict[str, Any]] = Field(default_factory=list)
    tool_calls: list[str] = Field(default_factory=list)
    data: dict[str, Any] = Field(default_factory=dict)


class AgentEvent(BaseModel):
    """Real-time execution event emitted to SSE subscribers and persisted."""

    run_id: str
    project_id: str
    seq: int
    timestamp: str
    event_type: Literal[
        "run_started", "agent_started", "agent_completed", "agent_failed",
        "agent_skipped", "run_completed", "run_failed",
    ]
    agent_name: str = ""
    role: str = ""
    feature_key: str = ""
    execution_mode: str = ""
    instruction_summary: str = ""
    status: str = ""
    model_used: str = ""
    fallback_used: bool = False
    fallback_reason: str = ""
    duration_ms: int = 0
    summary: str = ""
    selected_agents: list[str] = Field(default_factory=list)
    findings: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    validation_notes: list[str] = Field(default_factory=list)
    conflicts: list[dict[str, Any]] = Field(default_factory=list)
    approvals_required: list[dict[str, Any]] = Field(default_factory=list)
    tool_calls: list[str] = Field(default_factory=list)


class OrchestratorState(BaseModel):
    """Mutable shared state coordinated across agents during a single run."""

    model_config = {"arbitrary_types_allowed": True}

    run_id: str
    selected_agents: list[str] = Field(default_factory=list)
    step_results: dict[str, AgentResult] = Field(default_factory=dict)
    llm_calls: int = 0
    fallback_count: int = 0
    max_llm_calls: int = 3
    max_steps: int = 10
    second_review_requested: bool = False
    second_review_ran: bool = False

    # Intermediate typed artifacts produced by agents
    raw_extraction: dict[str, Any] = Field(default_factory=dict)
    extraction_obj: Any = None
    extraction_diag: dict[str, Any] = Field(default_factory=dict)
    flagged_items: dict[str, Any] = Field(default_factory=dict)
    question_updates: dict[str, Any] = Field(default_factory=dict)
    clarification_plan: dict[str, Any] = Field(default_factory=dict)
    conflict_plan: dict[str, Any] = Field(default_factory=dict)
    scope_plan: dict[str, Any] = Field(default_factory=dict)
    deliverables_plan: dict[str, Any] = Field(default_factory=dict)
    budget_plan: dict[str, Any] = Field(default_factory=dict)
    brief_plan: dict[str, Any] = Field(default_factory=dict)
    quality_verdict: dict[str, Any] = Field(default_factory=dict)
    intake_plan: dict[str, Any] = Field(default_factory=dict)
    final_payload: dict[str, Any] = Field(default_factory=dict)


EventEmitter = Callable[[AgentEvent], None]


class BaseAgent(ABC):
    """Reusable interface for all specialized BriefReady agents."""

    name: str
    role: str
    default_model_tier: Literal["strong", "lightweight", "deterministic"] = "lightweight"

    def should_run(self, ctx: AgentContext, state: OrchestratorState) -> bool:
        return True

    @abstractmethod
    def execute(
        self,
        db: Session,
        ctx: AgentContext,
        state: OrchestratorState,
    ) -> AgentResult:
        """Execute this agent's bounded task using ctx, state, and deterministic tools."""


def build_context(
    db: Session,
    project: Project,
    session_id: str,
    intent: AgentIntent,
    user_input: str = "",
    *,
    origin: str = "paste",
    use_ai: bool = True,
    metadata: dict[str, Any] | None = None,
) -> AgentContext:
    """Construct a session-isolated AgentContext from database state."""
    if project.session_id != session_id:
        raise PermissionError("Agents cannot access a project belonging to another session.")

    snaps = db.scalars(
        select(RequestSnapshot).where(RequestSnapshot.project_id == project.id).order_by(RequestSnapshot.seq)
    ).all()
    reqs = db.scalars(
        select(Requirement).where(Requirement.project_id == project.id, Requirement.status == "active")
    ).all()
    qs = db.scalars(
        select(Question).where(Question.project_id == project.id).order_by(Question.priority.desc(), Question.created_at)
    ).all()
    responses = db.scalars(
        select(ClientResponse).where(ClientResponse.project_id == project.id).order_by(ClientResponse.seq)
    ).all()
    conflicts = db.scalars(
        select(Conflict).where(Conflict.project_id == project.id).order_by(Conflict.created_at.desc())
    ).all()
    changes = db.scalars(
        select(ScopeChange).where(ScopeChange.project_id == project.id).order_by(ScopeChange.created_at.desc())
    ).all()
    prices = db.scalars(
        select(PricingFeature).where(PricingFeature.project_id == project.id).order_by(PricingFeature.created_at)
    ).all()
    versions = db.scalars(
        select(BriefVersion).where(BriefVersion.project_id == project.id).order_by(BriefVersion.version_no.desc())
    ).all()

    def ser_req(r: Requirement) -> dict[str, Any]:
        return {
            "id": r.id, "title": r.title, "field": r.field, "value": r.value,
            "category": r.category, "quote": r.quote, "origin": r.origin,
        }

    confirmed = [ser_req(r) for r in reqs if r.category == "confirmed"]
    unclear = [ser_req(r) for r in reqs if r.category == "unclear"]
    missing = [ser_req(r) for r in reqs if r.category == "missing"]
    excluded = [ser_req(r) for r in reqs if r.category == "excluded"]

    draft = next((v for v in versions if v.status == "draft"), None)

    return AgentContext(
        project_id=project.id,
        session_id=session_id,
        intent=intent,
        user_input=user_input,
        origin=origin,
        use_ai=use_ai,
        original_request=snaps[-1].text if snaps else "",
        confirmed_requirements=confirmed,
        unclear_requirements=unclear,
        missing_decisions=missing,
        excluded_requirements=excluded,
        previous_responses=[{"id": r.id, "seq": r.seq, "text": r.text, "summary": r.summary} for r in responses],
        clarification_history=[
            {
                "id": q.id, "code": q.code, "text": q.text, "field": q.field,
                "priority": q.priority, "status": q.status, "answer": q.answer,
                "answer_quote": q.answer_quote, "dismissed": q.dismissed,
            }
            for q in qs
        ],
        pending_conflicts=[
            {
                "id": c.id, "field": c.field, "previous_value": c.previous_value,
                "new_value": c.new_value, "status": c.status,
            }
            for c in conflicts if c.status == "open"
        ],
        scope_changes=[
            {
                "id": c.id, "feature_name": c.feature_name, "change_type": c.change_type,
                "decision": c.decision, "applied": c.applied,
            }
            for c in changes
        ],
        budget_constraints={
            "client_budget_paise": project.client_budget_paise,
            "budget_source": project.budget_source,
            "pricing_items": [
                {
                    "id": p.id, "name": p.name, "price_paise": p.price_paise,
                    "essential": p.essential, "priority": p.priority, "included": p.included,
                }
                for p in prices
            ],
        },
        saved_brief_versions=[
            {"id": v.id, "version_no": v.version_no, "status": v.status, "stale": v.stale}
            for v in versions if v.status == "approved"
        ],
        current_brief=draft.sections if draft else {},
        metadata=metadata or {},
    )


class EventBroker:
    """In-process pub/sub broker for real-time SSE streaming of AgentEvents."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._history: dict[str, list[AgentEvent]] = {}
        self._subscribers: dict[str, list[queue.Queue[AgentEvent | None]]] = {}

    def publish(self, event: AgentEvent) -> None:
        with self._lock:
            hist = self._history.setdefault(event.project_id, [])
            hist.append(event)
            if len(hist) > 100:
                del hist[:-100]
            subs = list(self._subscribers.get(event.project_id, []))
        for q in subs:
            q.put(event)

    def subscribe(self, project_id: str) -> tuple[list[AgentEvent], queue.Queue[AgentEvent | None]]:
        q: queue.Queue[AgentEvent | None] = queue.Queue()
        with self._lock:
            past = list(self._history.get(project_id, []))
            self._subscribers.setdefault(project_id, []).append(q)
        return past, q

    def unsubscribe(self, project_id: str, q: queue.Queue[AgentEvent | None]) -> None:
        with self._lock:
            subs = self._subscribers.get(project_id, [])
            if q in subs:
                subs.remove(q)


event_broker = EventBroker()


def utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
