"""Separate freelancer and client authentication roles."""
import sqlalchemy as sa
from alembic import op

revision = "0017_account_workspace_roles"
down_revision = "0016_unified_accounts"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("freelancer_accounts")}
    if "role" not in columns:
        with op.batch_alter_table("freelancer_accounts") as batch:
            batch.add_column(sa.Column("role", sa.String(length=16), nullable=False, server_default="freelancer"))
    tables = set(inspector.get_table_names())
    if {"client_connections", "projects"} <= tables:
        bind.execute(sa.text("""
            UPDATE freelancer_accounts
            SET role = 'client'
            WHERE EXISTS (
                SELECT 1 FROM client_connections cc
                WHERE cc.account_id = freelancer_accounts.id
            )
            AND NOT EXISTS (
                SELECT 1 FROM projects p
                WHERE p.session_id = freelancer_accounts.owner_session_id
            )
        """))


def downgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("freelancer_accounts")}
    if "role" in columns:
        with op.batch_alter_table("freelancer_accounts") as batch:
            batch.drop_column("role")
