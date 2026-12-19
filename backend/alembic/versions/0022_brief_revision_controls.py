"""Per-revision client sharing selection and revision deletion."""
import sqlalchemy as sa
from alembic import op

revision = "0022_brief_revision_controls"
down_revision = "0021_project_section_read_state"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("shared_briefs")}
    if "shared" not in columns:
        with op.batch_alter_table("shared_briefs") as batch:
            batch.add_column(sa.Column("shared", sa.Boolean(), nullable=False,
                                       server_default=sa.true()))
    if "deleted_at" not in columns:
        with op.batch_alter_table("shared_briefs") as batch:
            batch.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("shared_briefs")}
    if "deleted_at" in columns:
        with op.batch_alter_table("shared_briefs") as batch:
            batch.drop_column("deleted_at")
    if "shared" in columns:
        with op.batch_alter_table("shared_briefs") as batch:
            batch.drop_column("shared")
