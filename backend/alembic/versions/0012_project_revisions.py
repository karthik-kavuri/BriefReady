"""Persist project content revisions."""
from alembic import op
from app.revision_models import ProjectRevision
revision = "0012_project_revisions"
down_revision = "0011_message_interactions"
branch_labels = None
depends_on = None

def upgrade():
    ProjectRevision.__table__.create(op.get_bind(), checkfirst=True)

def downgrade():
    ProjectRevision.__table__.drop(op.get_bind(), checkfirst=True)
