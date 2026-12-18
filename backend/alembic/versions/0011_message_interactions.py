"""Retain the legacy message migration identifier used by existing databases."""
import sqlalchemy as sa
from alembic import op

revision = "0011_message_interactions"
down_revision = "0010_project_group_setup"
branch_labels = None
depends_on = None


def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("project_messages")}
    if "reply_to_id" not in columns:
        op.add_column("project_messages", sa.Column("reply_to_id", sa.String(64), nullable=True))


    from app.collaboration_models import ProjectMessageReaction
    ProjectMessageReaction.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    with op.batch_alter_table("project_messages") as batch:
        batch.drop_column("reply_to_id")
