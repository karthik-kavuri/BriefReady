"""Persistent project membership, discussion, and review records."""
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models import _uuid, utcnow


class ProjectMember(Base):
    __tablename__ = "project_members"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(16), default="active")
    permissions: Mapped[list] = mapped_column(JSON, default=list)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(160))
    encrypted_credentials: Mapped[str] = mapped_column(Text)
    generation: Mapped[int] = mapped_column(Integer, default=1)


class ClientConnection(Base):
    __tablename__ = "client_connections"
    __table_args__ = (
        UniqueConstraint("browser_hash", "member_id"),
        Index(
            "uq_client_connections_account_member",
            "account_id",
            "member_id",
            unique=True,
            sqlite_where=text("account_id IS NOT NULL"),
            postgresql_where=text("account_id IS NOT NULL"),
        ),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    browser_hash: Mapped[str] = mapped_column(String(64), index=True)
    member_id: Mapped[str] = mapped_column(ForeignKey("project_members.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[str | None] = mapped_column(
        ForeignKey(
            "freelancer_accounts.id",
            ondelete="CASCADE",
            name="fk_client_connections_account_id_freelancer_accounts",
        ),
        index=True,
        nullable=True,
    )
    generation: Mapped[int] = mapped_column(Integer)
    project_label: Mapped[str] = mapped_column(String(200))
    freelancer_label: Mapped[str] = mapped_column(String(200))
    expires_at = mapped_column(DateTime(timezone=True), nullable=False)


class ProjectMessage(Base):
    __tablename__ = "project_messages"
    __table_args__ = (Index("ix_group_message_order", "project_id", "created_at", "id"),
                      UniqueConstraint("project_id", "actor_id", "request_id"))
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[str] = mapped_column(String(64))
    actor_name: Mapped[str] = mapped_column(String(200))
    actor_role: Mapped[str] = mapped_column(String(120))
    request_id: Mapped[str] = mapped_column(String(64))
    body: Mapped[str] = mapped_column(Text)
    reply_to_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    visibility: Mapped[str] = mapped_column(String(36), default="shared", server_default="shared")
    created_at = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProjectMessageReaction(Base):
    __tablename__ = "project_message_reactions"
    __table_args__ = (UniqueConstraint("project_id", "message_id", "actor_id", "emoji"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    message_id: Mapped[str] = mapped_column(ForeignKey("project_messages.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[str] = mapped_column(String(64))
    emoji: Mapped[str] = mapped_column(String(16))


class ProjectActivity(Base):
    __tablename__ = "project_activity"
    __table_args__ = (Index("ix_group_activity_order", "project_id", "created_at", "id"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[str] = mapped_column(String(64))
    actor_name: Mapped[str] = mapped_column(String(200))
    actor_role: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(36))
    description: Mapped[str] = mapped_column(Text)
    entity_id: Mapped[str] = mapped_column(String(64), default="")
    visibility: Mapped[str] = mapped_column(String(36), default="shared")
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class GroupReadState(Base):
    __tablename__ = "group_read_state"
    __table_args__ = (UniqueConstraint("project_id", "actor_id"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[str] = mapped_column(String(64))
    chat_seen_at = mapped_column(DateTime(timezone=True), nullable=True)
    chat_seen_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    activity_seen_at = mapped_column(DateTime(timezone=True), nullable=True)
    activity_seen_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    comment_seen_at = mapped_column(DateTime(timezone=True), nullable=True)
    comment_seen_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class ProjectSectionReadState(Base):
    __tablename__ = "project_section_read_state"
    __table_args__ = (UniqueConstraint("project_id", "actor_id", "section"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[str] = mapped_column(String(64))
    section: Mapped[str] = mapped_column(String(32))
    seen_at = mapped_column(DateTime(timezone=True), nullable=True)
    seen_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class ActivityComment(Base):
    __tablename__ = "activity_comments"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    activity_id: Mapped[str] = mapped_column(ForeignKey("project_activity.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[str] = mapped_column(String(64))
    actor_name: Mapped[str] = mapped_column(String(200))
    actor_role: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text)
    revisions: Mapped[list] = mapped_column(JSON, default=list)
    created_at = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    deleted_at = mapped_column(DateTime(timezone=True), nullable=True)


class CollaborationReview(Base):
    __tablename__ = "collaboration_reviews"
    __table_args__ = (UniqueConstraint("project_id", "kind", "entity_id", "actor_id", "revision"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[str] = mapped_column(String(64))
    actor_name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[str] = mapped_column(String(64), default="")
    revision: Mapped[str] = mapped_column(String(64))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SharedBrief(Base):
    __tablename__ = "shared_briefs"
    __table_args__ = (UniqueConstraint("project_id", "revision"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    revision: Mapped[str] = mapped_column(String(64))
    content: Mapped[str] = mapped_column(Text)
    document: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    approvers: Mapped[list] = mapped_column(JSON, default=list)
    shared: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", nullable=False)
    created_at = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    deleted_at = mapped_column(DateTime(timezone=True), nullable=True)


class CollaborationAIResult(Base):
    __tablename__ = "collaboration_ai"
    __table_args__ = (UniqueConstraint("project_id", "task", "revision"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    task: Mapped[str] = mapped_column(String(36))
    revision: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(80))
    result: Mapped[dict] = mapped_column(JSON)
    elapsed_ms: Mapped[int] = mapped_column(Integer)
    created_at = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


COLLABORATION_TABLES = [model.__table__ for model in (
    ProjectMember, ClientConnection, ProjectMessage, ProjectMessageReaction, ProjectActivity, GroupReadState,
    ActivityComment, CollaborationReview, SharedBrief, CollaborationAIResult,
)]
