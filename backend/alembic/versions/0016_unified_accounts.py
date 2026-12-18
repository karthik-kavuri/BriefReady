"""Add email accounts and account-persistent client connections."""
import sqlalchemy as sa
from alembic import op

revision = "0016_unified_accounts"
down_revision = "0015_evidence_suggestions"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    account_columns = {column["name"]: column for column in inspector.get_columns("freelancer_accounts")}

    with op.batch_alter_table("freelancer_accounts") as batch:
        if "email" not in account_columns:
            batch.add_column(sa.Column("email", sa.String(length=254), nullable=True))
        if "is_demo" not in account_columns:
            batch.add_column(sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()))
        if "demo_workspace" not in account_columns:
            batch.add_column(sa.Column("demo_workspace", sa.String(length=16), nullable=True))
        if "demo_expires_at" not in account_columns:
            batch.add_column(sa.Column("demo_expires_at", sa.DateTime(timezone=True), nullable=True))
        username = account_columns["username"]
        if not username["nullable"] or getattr(username["type"], "length", 0) != 254:
            batch.alter_column(
                "username",
                existing_type=username["type"],
                type_=sa.String(length=254),
                nullable=True,
            )

    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("freelancer_accounts")}
    if "uq_freelancer_accounts_email" not in indexes:
        op.create_index("uq_freelancer_accounts_email", "freelancer_accounts", ["email"], unique=True)

    connection_columns = {column["name"] for column in sa.inspect(bind).get_columns("client_connections")}
    if "account_id" not in connection_columns:
        with op.batch_alter_table("client_connections") as batch:
            batch.add_column(sa.Column("account_id", sa.String(length=64), nullable=True))
            batch.create_foreign_key(
                "fk_client_connections_account_id_freelancer_accounts",
                "freelancer_accounts",
                ["account_id"],
                ["id"],
                ondelete="CASCADE",
            )

    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("client_connections")}
    if "ix_client_connections_account_id" not in indexes:
        op.create_index("ix_client_connections_account_id", "client_connections", ["account_id"])
    if "uq_client_connections_account_member" not in indexes:
        op.create_index(
            "uq_client_connections_account_member",
            "client_connections",
            ["account_id", "member_id"],
            unique=True,
            sqlite_where=sa.text("account_id IS NOT NULL"),
            postgresql_where=sa.text("account_id IS NOT NULL"),
        )


def downgrade():
    op.drop_index("uq_client_connections_account_member", table_name="client_connections")
    op.drop_index("ix_client_connections_account_id", table_name="client_connections")
    with op.batch_alter_table("client_connections") as batch:
        batch.drop_constraint("fk_client_connections_account_id_freelancer_accounts", type_="foreignkey")
        batch.drop_column("account_id")
    op.drop_index("uq_freelancer_accounts_email", table_name="freelancer_accounts")
    with op.batch_alter_table("freelancer_accounts") as batch:
        batch.drop_column("demo_expires_at")
        batch.drop_column("demo_workspace")
        batch.drop_column("is_demo")
        batch.drop_column("email")
        batch.alter_column(
            "username",
            existing_type=sa.String(length=254),
            type_=sa.String(length=80),
            nullable=False,
        )
