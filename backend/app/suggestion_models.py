"""Immutable suggestion provenance with per-audience review state."""
from sqlalchemy import ForeignKey, JSON, String, Text, DateTime, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base
from app.models import _uuid, utcnow


class ProjectSuggestion(Base):
    __tablename__ = "project_suggestions"
    __table_args__ = (UniqueConstraint("project_id", "audience", "revision", "surface", "target_id", "fingerprint"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    audience: Mapped[str] = mapped_column(String(100), index=True)
    revision: Mapped[str] = mapped_column(String(64), index=True)
    surface: Mapped[str] = mapped_column(String(24))
    target_id: Mapped[str] = mapped_column(String(100), default="")
    fingerprint: Mapped[str] = mapped_column(String(64))
    data: Mapped[dict] = mapped_column(JSON)
    model: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    edited_text: Mapped[str] = mapped_column(Text, default="")
    entity_id: Mapped[str] = mapped_column(String(64), default="")
    created_at = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
