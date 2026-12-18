"""Accounts keep workspace ownership and client connections stable across browsers."""
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models import _uuid


class FreelancerAccount(Base):
    __tablename__ = "freelancer_accounts"
    __table_args__ = (Index("uq_freelancer_accounts_email", "email", unique=True),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    owner_session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), unique=True)
    username: Mapped[str | None] = mapped_column(String(254), unique=True, nullable=True)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    role: Mapped[str] = mapped_column(String(16), default="freelancer", server_default="freelancer", nullable=False)
    display_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(160))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    demo_workspace: Mapped[str | None] = mapped_column(String(16), nullable=True)
    demo_expires_at = mapped_column(DateTime(timezone=True), nullable=True)


class FreelancerLogin(Base):
    __tablename__ = "freelancer_logins"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("freelancer_accounts.id", ondelete="CASCADE"), index=True)
    expires_at = mapped_column(DateTime(timezone=True), nullable=False)
