"""Store immutable implementation plan revisions."""
from alembic import op

from app.planning_models import PlanRevision

revision = "0009_plan_revisions"
down_revision = "0008_freelancer_accounts"
branch_labels = None
depends_on = None


def upgrade():
    PlanRevision.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    PlanRevision.__table__.drop(op.get_bind(), checkfirst=True)
