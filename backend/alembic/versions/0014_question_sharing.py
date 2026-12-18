"""Add explicit freelancer sharing state to clarification questions."""
import sqlalchemy as sa
from alembic import op

revision = "0014_question_sharing"
down_revision = "0013_published_documents"
branch_labels = None
depends_on = None


def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("questions")}
    if "shared" not in columns:
        op.add_column("questions", sa.Column("shared", sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("questions")}
    if "shared" in columns:
        op.drop_column("questions", "shared")
