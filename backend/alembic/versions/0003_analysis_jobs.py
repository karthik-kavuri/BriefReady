"""Add analysis_jobs table for background AI processing."""

from alembic import op
import sqlalchemy as sa

revision = "0003_analysis_jobs"
down_revision = "0002_response_evidence"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if "analysis_jobs" not in set(inspector.get_table_names()):
        op.create_table(
            "analysis_jobs",
            sa.Column("id", sa.String(length=64), primary_key=True),
            sa.Column("project_id", sa.String(length=64), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("kind", sa.String(length=32), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="queued", index=True),
            sa.Column("stage", sa.String(length=32), nullable=False, server_default="queued"),
            sa.Column("progress_message", sa.String(length=300), nullable=False, server_default="Queued for analysis…"),
            sa.Column("payload_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("result_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("error", sa.Text(), nullable=False, server_default=""),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade():
    op.drop_table("analysis_jobs")
