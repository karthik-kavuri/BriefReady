"""SQLAlchemy models for BriefReady.

Monetary values are integer minor units. The legacy paise column names are
retained for database and API compatibility.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger, Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class AnonSession(Base, TimestampMixin):
    """Anonymous browser session. No login, no PII."""

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    projects: Mapped[list["Project"]] = relationship(back_populates="session")


class Project(Base, TimestampMixin):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), default="Untitled project")
    client_name: Mapped[str] = mapped_column(String(200), default="")
    group_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    group_description: Mapped[str] = mapped_column(String(500), default="", server_default="")
    status: Mapped[str] = mapped_column(String(32), default="draft")
    # "draft" | "analyzed" | "clarifying" | "priced" | "approved"

    currency: Mapped[str] = mapped_column(String(3), default="INR", server_default="INR")
    rate_per_inr: Mapped[str | None] = mapped_column(String(32), nullable=True)
    plan_json: Mapped[str] = mapped_column(Text, default="{}", server_default="{}")
    client_budget_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    budget_source: Mapped[str] = mapped_column(String(32), default="unknown")
    brief_shared: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    # "client" | "manual" | "unknown"

    analysis_state: Mapped[str] = mapped_column(String(16), default="idle")
    # "idle" | "running" | "done" | "failed"
    analysis_error: Mapped[str] = mapped_column(Text, default="")
    last_model: Mapped[str] = mapped_column(String(80), default="")

    session: Mapped[AnonSession] = relationship(back_populates="projects")
    snapshots: Mapped[list["RequestSnapshot"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="RequestSnapshot.seq"
    )
    requirements: Mapped[list["Requirement"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    questions: Mapped[list["Question"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    responses: Mapped[list["ClientResponse"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="ClientResponse.seq"
    )
    scope_changes: Mapped[list["ScopeChange"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    pricing: Mapped[list["PricingFeature"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    briefs: Mapped[list["BriefVersion"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="BriefVersion.version_no"
    )
    deliverables: Mapped[list["Deliverable"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    conflicts: Mapped[list["Conflict"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    jobs: Mapped[list["AnalysisJob"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="AnalysisJob.created_at.desc()"
    )
    agent_runs: Mapped[list["AgentRun"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="AgentRun.created_at.desc()"
    )


class RequestSnapshot(Base):
    """Immutable copy of the client request text. Never mutated after insert."""

    __tablename__ = "request_snapshots"
    __table_args__ = (UniqueConstraint("project_id", "seq", name="uq_snapshot_seq"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    seq: Mapped[int] = mapped_column(Integer, default=1)
    text: Mapped[str] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(String(16), default="paste")  # paste | sample | edit
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project] = relationship(back_populates="snapshots")


class Requirement(Base):
    __tablename__ = "requirements"
    __table_args__ = (Index("ix_requirements_project_cat", "project_id", "category"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    snapshot_id: Mapped[str | None] = mapped_column(
        ForeignKey("request_snapshots.id", ondelete="SET NULL"), nullable=True
    )
    response_id: Mapped[str | None] = mapped_column(
        ForeignKey("client_responses.id", ondelete="SET NULL"), nullable=True
    )

    field: Mapped[str] = mapped_column(String(48), default="feature")
    title: Mapped[str] = mapped_column(String(300))
    value: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(16), default="confirmed")
    # confirmed | unclear | missing | excluded
    quote: Mapped[str] = mapped_column(Text, default="")
    quote_start: Mapped[int] = mapped_column(Integer, default=-1)
    quote_end: Mapped[int] = mapped_column(Integer, default=-1)
    explanation: Mapped[str] = mapped_column(Text, default="")
    origin: Mapped[str] = mapped_column(String(12), default="hybrid")  # llm | rule | manual
    status: Mapped[str] = mapped_column(String(16), default="active")  # active | superseded
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project] = relationship(back_populates="requirements")


class Question(Base, TimestampMixin):
    __tablename__ = "questions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    requirement_id: Mapped[str | None] = mapped_column(
        ForeignKey("requirements.id", ondelete="SET NULL"), nullable=True
    )
    code: Mapped[str] = mapped_column(String(16), default="")
    text: Mapped[str] = mapped_column(Text)
    field: Mapped[str] = mapped_column(String(48), default="general")
    priority: Mapped[int] = mapped_column(Integer, default=3)  # 1..5
    status: Mapped[str] = mapped_column(String(16), default="open")  # open | answered
    answer: Mapped[str] = mapped_column(Text, default="")
    answer_quote: Mapped[str] = mapped_column(Text, default="")
    answer_response_id: Mapped[str | None] = mapped_column(
        ForeignKey("client_responses.id", ondelete="SET NULL"), nullable=True
    )
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    origin: Mapped[str] = mapped_column(String(12), default="hybrid")  # llm | rule | manual
    dismissed: Mapped[bool] = mapped_column(Boolean, default=False)
    shared: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    shared_with: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)

    project: Mapped[Project] = relationship(back_populates="questions")


class ClientResponse(Base):
    __tablename__ = "client_responses"
    __table_args__ = (UniqueConstraint("project_id", "seq", name="uq_response_seq"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    seq: Mapped[int] = mapped_column(Integer, default=1)
    text: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text, default="")
    analysis_json: Mapped[str] = mapped_column(Text, default="{}", server_default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project] = relationship(back_populates="responses")


class Conflict(Base):
    __tablename__ = "conflicts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    response_id: Mapped[str | None] = mapped_column(
        ForeignKey("client_responses.id", ondelete="SET NULL"), nullable=True
    )
    field: Mapped[str] = mapped_column(String(48))
    previous_value: Mapped[str] = mapped_column(Text, default="")
    new_value: Mapped[str] = mapped_column(Text, default="")
    previous_quote: Mapped[str] = mapped_column(Text, default="")
    new_quote: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="open")  # open | resolved | dismissed
    resolution: Mapped[str] = mapped_column(String(16), default="")
    resolved_value: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped[Project] = relationship(back_populates="conflicts")


class ScopeChange(Base):
    __tablename__ = "scope_changes"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    response_id: Mapped[str | None] = mapped_column(
        ForeignKey("client_responses.id", ondelete="SET NULL"), nullable=True
    )
    feature_name: Mapped[str] = mapped_column(String(200))
    change_type: Mapped[str] = mapped_column(String(16), default="add")  # add | remove | modify
    previous_scope: Mapped[str] = mapped_column(Text, default="")
    proposed_scope: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    quote: Mapped[str] = mapped_column(Text, default="")
    price_impact_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    decision: Mapped[str] = mapped_column(String(16), default="pending")  # pending | yes | no | later
    applied: Mapped[bool] = mapped_column(Boolean, default=False)
    applied_cost_delta: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project] = relationship(back_populates="scope_changes")


class PricingFeature(Base, TimestampMixin):
    __tablename__ = "pricing_features"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    reason: Mapped[str] = mapped_column(Text, default="")
    price_paise: Mapped[int] = mapped_column(BigInteger, default=0)
    essential: Mapped[bool] = mapped_column(Boolean, default=True)
    priority: Mapped[int] = mapped_column(Integer, default=3)  # 1..5
    included: Mapped[bool] = mapped_column(Boolean, default=True)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    origin: Mapped[str] = mapped_column(String(12), default="estimate")  # estimate | manual
    requirement_id: Mapped[str | None] = mapped_column(
        ForeignKey("requirements.id", ondelete="SET NULL"), nullable=True
    )

    project: Mapped[Project] = relationship(back_populates="pricing")


class BriefVersion(Base, TimestampMixin):
    __tablename__ = "brief_versions"
    __table_args__ = (UniqueConstraint("project_id", "version_no", name="uq_brief_version"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    version_no: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft | approved
    content: Mapped[str] = mapped_column(Text, default="{}")  # JSON sections
    edited_fields: Mapped[str] = mapped_column(Text, default="[]")  # JSON list
    stale: Mapped[bool] = mapped_column(Boolean, default=False)
    approval_note: Mapped[str] = mapped_column(Text, default="")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped[Project] = relationship(back_populates="briefs")

    @property
    def sections(self) -> dict:
        try:
            return json.loads(self.content or "{}")
        except json.JSONDecodeError:
            return {}


class Deliverable(Base, TimestampMixin):
    __tablename__ = "deliverables"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(String(300))
    origin: Mapped[str] = mapped_column(String(12), default="confirmed")  # confirmed | proposed
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    requirement_id: Mapped[str | None] = mapped_column(
        ForeignKey("requirements.id", ondelete="SET NULL"), nullable=True
    )

    project: Mapped[Project] = relationship(back_populates="deliverables")


class AnalysisJob(Base, TimestampMixin):
    """Background AI analysis / reply-processing job for a project."""

    __tablename__ = "analysis_jobs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(32))  # analyze_request | reanalyze | process_response
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)  # queued | running | done | failed
    stage: Mapped[str] = mapped_column(String(32), default="queued")
    progress_message: Mapped[str] = mapped_column(String(300), default="Queued for analysis…")
    payload_json: Mapped[str] = mapped_column(Text, default="{}")
    result_json: Mapped[str] = mapped_column(Text, default="{}")
    error: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped[Project] = relationship(back_populates="jobs")


class AgentRun(Base, TimestampMixin):
    """Persisted execution record for a multi-agent orchestrator run."""

    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    session_id: Mapped[str] = mapped_column(String(64), index=True)
    job_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    intent: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(16), default="running", index=True)
    selected_agents_json: Mapped[str] = mapped_column(Text, default="[]")
    total_duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    llm_calls: Mapped[int] = mapped_column(Integer, default=0)
    fallback_count: Mapped[int] = mapped_column(Integer, default=0)
    summary: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")

    project: Mapped[Project] = relationship(back_populates="agent_runs")
    steps: Mapped[list["AgentStep"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="AgentStep.seq"
    )


class AgentStep(Base):
    """Individual specialized agent execution step within an AgentRun."""

    __tablename__ = "agent_steps"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="CASCADE"), index=True
    )
    seq: Mapped[int] = mapped_column(Integer, default=1)
    agent_name: Mapped[str] = mapped_column(String(64))
    role: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(16), default="pending")
    model_used: Mapped[str] = mapped_column(String(80), default="")
    fallback_used: Mapped[bool] = mapped_column(Boolean, default=False)
    fallback_reason: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    summary: Mapped[str] = mapped_column(Text, default="")
    output_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    run: Mapped[AgentRun] = relationship(back_populates="steps")
