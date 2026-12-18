"""Store project currency and implementation plans."""
from alembic import op
import sqlalchemy as sa

revision = "0005_project_planning"
down_revision = "0004_agent_runs"
branch_labels = None
depends_on = None


AMOUNT_COLUMNS = {
    "projects": ("client_budget_paise",),
    "pricing_features": ("price_paise",),
    "scope_changes": ("price_impact_paise", "applied_cost_delta"),
}


def upgrade():
    existing = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("projects")}
    for column in (
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("rate_per_inr", sa.String(32), nullable=True),
        sa.Column("plan_json", sa.Text(), nullable=False, server_default="{}"),
    ):
        if column.name not in existing:
            op.add_column("projects", column)

    if op.get_bind().dialect.name == "postgresql":
        for table, columns in AMOUNT_COLUMNS.items():
            for column in columns:
                op.alter_column(table, column, type_=sa.BigInteger())


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        for table, columns in AMOUNT_COLUMNS.items():
            for column in columns:
                op.alter_column(table, column, type_=sa.Integer())
    op.drop_column("projects", "plan_json")
    op.drop_column("projects", "rate_per_inr")
    op.drop_column("projects", "currency")
