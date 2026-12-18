"""Allow clarification questions to be shared with selected clients."""
import sqlalchemy as sa
from alembic import op

revision = "0018_question_recipients"
down_revision = "0017_account_workspace_roles"
branch_labels = None
depends_on = None


def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("questions")}
    if "shared_with" not in columns:
        with op.batch_alter_table("questions") as batch:
            batch.add_column(sa.Column("shared_with", sa.JSON(), nullable=True))


def downgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("questions")}
    if "shared_with" in columns:
        with op.batch_alter_table("questions") as batch:
            batch.drop_column("shared_with")
