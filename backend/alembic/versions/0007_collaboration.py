"""Add project collaboration without rewriting existing projects."""
from alembic import op

from app.collaboration_models import COLLABORATION_TABLES

revision = "0007_collaboration"
down_revision = "0006_archive_scope_prices"
branch_labels = None
depends_on = None


def upgrade():
    for table in COLLABORATION_TABLES:
        table.create(op.get_bind(), checkfirst=True)


def downgrade():
    for table in reversed(COLLABORATION_TABLES):
        table.drop(op.get_bind(), checkfirst=True)
