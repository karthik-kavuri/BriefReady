"""Add agent_runs and agent_steps tables for multi-agent execution history."""

from alembic import op
import sqlalchemy as sa

revision = "0004_agent_runs"
down_revision = "0003_analysis_jobs"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "agent_runs" not in tables:
        op.create_table(
            "agent_runs",
            sa.Column("id", sa.String(length=64), primary_key=True),
            sa.Column("project_id", sa.String(length=64), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("session_id", sa.String(length=64), nullable=False, index=True),
            sa.Column("job_id", sa.String(length=64), nullable=True, index=True),
            sa.Column("intent", sa.String(length=40), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="running", index=True),
            sa.Column("selected_agents_json", sa.Text(), nullable=False, server_default="[]"),
            sa.Column("total_duration_ms", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("llm_calls", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("fallback_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("summary", sa.Text(), nullable=False, server_default=""),
            sa.Column("error", sa.Text(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    if "agent_steps" not in tables:
        op.create_table(
            "agent_steps",
            sa.Column("id", sa.String(length=64), primary_key=True),
            sa.Column("run_id", sa.String(length=64), sa.ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("seq", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("agent_name", sa.String(length=64), nullable=False),
            sa.Column("role", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
            sa.Column("model_used", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("fallback_used", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("fallback_reason", sa.Text(), nullable=False, server_default=""),
            sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("summary", sa.Text(), nullable=False, server_default=""),
            sa.Column("output_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade():
    op.drop_table("agent_steps")
    op.drop_table("agent_runs")
