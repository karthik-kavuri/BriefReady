"""Unified live brief: persistent sharing flag and ordered immutable revisions."""
import sqlalchemy as sa
from alembic import op

revision = "0019_unified_live_brief"
down_revision = "0018_question_recipients"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    project_columns = {column["name"] for column in inspector.get_columns("projects")}
    if "brief_shared" not in project_columns:
        with op.batch_alter_table("projects") as batch:
            batch.add_column(sa.Column("brief_shared", sa.Boolean(), nullable=False,
                                       server_default=sa.false()))
    brief_columns = {column["name"] for column in inspector.get_columns("shared_briefs")}
    if "number" not in brief_columns:
        with op.batch_alter_table("shared_briefs") as batch:
            batch.add_column(sa.Column("number", sa.Integer(), nullable=True))

    projects = sa.table("projects", sa.column("id"), sa.column("brief_shared"))
    briefs = sa.table("shared_briefs", sa.column("id"), sa.column("project_id"),
                      sa.column("number"), sa.column("created_at"))
    shared_projects = bind.execute(sa.select(briefs.c.project_id).distinct()).scalars().all()
    if shared_projects:
        bind.execute(projects.update().where(projects.c.id.in_(shared_projects))
                     .values(brief_shared=True))
    rows = bind.execute(sa.select(briefs.c.id, briefs.c.project_id)
                        .order_by(briefs.c.project_id, briefs.c.created_at, briefs.c.id)).all()
    counters = {}
    for brief_id, project_id in rows:
        number = counters.get(project_id, 0) + 1
        counters[project_id] = number
        bind.execute(briefs.update().where(briefs.c.id == brief_id).values(number=number))


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    brief_columns = {column["name"] for column in inspector.get_columns("shared_briefs")}
    if "number" in brief_columns:
        with op.batch_alter_table("shared_briefs") as batch:
            batch.drop_column("number")
    project_columns = {column["name"] for column in inspector.get_columns("projects")}
    if "brief_shared" in project_columns:
        with op.batch_alter_table("projects") as batch:
            batch.drop_column("brief_shared")
