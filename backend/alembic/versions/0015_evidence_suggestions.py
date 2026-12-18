"""Persist suggestion provenance, audience boundaries and review outcomes."""
from alembic import op

revision = "0015_evidence_suggestions"
down_revision = "0014_question_sharing"
branch_labels = None
depends_on = None


def upgrade():
    from app.suggestion_models import ProjectSuggestion
    ProjectSuggestion.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    op.drop_table("project_suggestions")
