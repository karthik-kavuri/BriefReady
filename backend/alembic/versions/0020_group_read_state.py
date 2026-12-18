"""Track which collaboration messages and activity each member has seen."""
import sqlalchemy as sa
from alembic import op

revision = "0020_group_read_state"
down_revision = "0019_unified_live_brief"
branch_labels = None
depends_on = None


def upgrade():
    if "group_read_state" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            "group_read_state",
            sa.Column("id", sa.String(length=64), primary_key=True),
            sa.Column("project_id", sa.String(length=64),
                      sa.ForeignKey("projects.id", ondelete="CASCADE"),
                      nullable=False, index=True),
            sa.Column("actor_id", sa.String(length=64), nullable=False),
            sa.Column("chat_seen_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("chat_seen_id", sa.String(length=64), nullable=True),
            sa.Column("activity_seen_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("activity_seen_id", sa.String(length=64), nullable=True),
            sa.Column("comment_seen_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("comment_seen_id", sa.String(length=64), nullable=True),
            sa.UniqueConstraint("project_id", "actor_id"),
        )


def downgrade():
    if "group_read_state" in sa.inspect(op.get_bind()).get_table_names():
        op.drop_table("group_read_state")
