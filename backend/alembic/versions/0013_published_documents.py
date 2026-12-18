"""Store exact rich documents in immutable publications."""
import sqlalchemy as sa
from alembic import op

revision = "0013_published_documents"
down_revision = "0012_message_visibility"
branch_labels = None
depends_on = None


def upgrade():
    existing = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("shared_briefs")}
    if "document" not in existing:
        op.add_column("shared_briefs", sa.Column("document", sa.JSON(), nullable=True))
    from app.collaboration_models import ProjectMessageReaction
    ProjectMessageReaction.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    op.drop_column("shared_briefs", "document")
