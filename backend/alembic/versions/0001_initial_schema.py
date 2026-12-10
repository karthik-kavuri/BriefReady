"""Initial BriefReady schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-10

The first revision materialises the SQLAlchemy metadata directly. Later
revisions are written as explicit, incremental operations.
"""
from alembic import op

from app.db import Base
from app import models  # noqa: F401  (register models on Base.metadata)

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
