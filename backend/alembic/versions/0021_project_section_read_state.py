"""Persist per-section unread cursors for shared project updates."""
import sqlalchemy as sa
from alembic import op

revision = "0021_project_section_read_state"
down_revision = "0020_group_read_state"
branch_labels = None
depends_on = None


def upgrade():
    if "project_section_read_state" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            "project_section_read_state",
            sa.Column("id", sa.String(length=64), primary_key=True),
            sa.Column("project_id", sa.String(length=64),
                      sa.ForeignKey("projects.id", ondelete="CASCADE"),
                      nullable=False, index=True),
            sa.Column("actor_id", sa.String(length=64), nullable=False),
            sa.Column("section", sa.String(length=32), nullable=False),
            sa.Column("seen_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("seen_id", sa.String(length=64), nullable=True),
            sa.UniqueConstraint("project_id", "actor_id", "section"),
        )


def downgrade():
    if "project_section_read_state" in sa.inspect(op.get_bind()).get_table_names():
        op.drop_table("project_section_read_state")
