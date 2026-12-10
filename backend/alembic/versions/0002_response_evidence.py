"""Retain response analysis and actual scope cost deltas."""

from alembic import op
import sqlalchemy as sa

revision = "0002_response_evidence"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    # Revision 0001 creates current metadata on fresh installations. Existing
    # installations need the additive columns without altering historical rows.
    inspector = sa.inspect(op.get_bind())
    if "analysis_json" not in {
        c["name"] for c in inspector.get_columns("client_responses")
    }:
        op.add_column(
            "client_responses",
            sa.Column("analysis_json", sa.Text(), nullable=False, server_default="{}"),
        )
    if "applied_cost_delta" not in {
        c["name"] for c in inspector.get_columns("scope_changes")
    }:
        op.add_column(
            "scope_changes",
            sa.Column(
                "applied_cost_delta", sa.Integer(), nullable=False, server_default="0"
            ),
        )


def downgrade():
    op.drop_column("scope_changes", "applied_cost_delta")
    op.drop_column("client_responses", "analysis_json")
