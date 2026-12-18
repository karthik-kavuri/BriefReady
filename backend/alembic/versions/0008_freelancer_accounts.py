"""Add optional sign-in for a freelancer's existing project ownership."""
from alembic import op

from app.account_models import FreelancerAccount, FreelancerLogin

revision = "0008_freelancer_accounts"
down_revision = "0007_collaboration"
branch_labels = None
depends_on = None


def upgrade():
    FreelancerAccount.__table__.create(op.get_bind(), checkfirst=True)
    FreelancerLogin.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    FreelancerLogin.__table__.drop(op.get_bind(), checkfirst=True)
    FreelancerAccount.__table__.drop(op.get_bind(), checkfirst=True)
