"""Require explicit setup of new project groups."""

import sqlalchemy as sa
from alembic import op

revision = "0010_project_group_setup"
down_revision = "0009_plan_revisions"
branch_labels = None
depends_on = None


def upgrade():
    existing = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("projects")}
    for column in (
        sa.Column("group_name", sa.String(200), nullable=True),
        sa.Column("group_description", sa.String(500), nullable=False, server_default=""),
    ):
        if column.name not in existing:
            op.add_column("projects", column)
    op.execute("""
        UPDATE projects SET group_name = name
        WHERE group_name IS NULL AND (
            EXISTS (SELECT 1 FROM project_members WHERE project_members.project_id = projects.id)
            OR EXISTS (SELECT 1 FROM project_messages WHERE project_messages.project_id = projects.id)
            OR EXISTS (SELECT 1 FROM shared_briefs WHERE shared_briefs.project_id = projects.id)
        )
    """)


def downgrade():
    op.drop_column("projects", "group_description")
    op.drop_column("projects", "group_name")
