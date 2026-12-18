"""Preserve prices for removed scope without offering them for optimization."""
from alembic import op
import sqlalchemy as sa

revision = "0006_archive_scope_prices"
down_revision = "0005_project_planning"
branch_labels = None
depends_on = None


def upgrade():
    fields = sa.inspect(op.get_bind()).get_columns("pricing_features")
    if not any(column["name"] == "archived" for column in fields):
        op.add_column("pricing_features", sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.execute(sa.text("""
        UPDATE pricing_features SET archived = true, included = false, essential = false
        WHERE included = false AND (
            EXISTS (
                SELECT 1 FROM requirements q
                WHERE q.id = pricing_features.requirement_id AND (q.status != 'active' OR q.category != 'confirmed')
            ) OR EXISTS (
                SELECT 1 FROM scope_changes s
                WHERE s.project_id = pricing_features.project_id
                  AND lower(s.feature_name) = lower(pricing_features.name)
                  AND s.decision = 'yes' AND s.applied = true
                  AND (s.change_type = 'remove' OR s.proposed_scope = 'Defer to a future phase')
            )
        )
        AND NOT EXISTS (
            SELECT 1 FROM requirements q
            WHERE q.project_id = pricing_features.project_id AND lower(q.title) = lower(pricing_features.name)
              AND q.status = 'active' AND q.category = 'confirmed'
        )
    """))


def downgrade():
    op.drop_column("pricing_features", "archived")
