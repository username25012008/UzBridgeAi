"""Preserve the verified full date while retaining legacy year-only records."""
from alembic import op
import sqlalchemy as sa

revision = "ae54623f8801"
down_revision = "08c742a29c04"
branch_labels = depends_on = None


def upgrade():
    op.add_column("citizen_personal_data", sa.Column("birth_date", sa.String(10), nullable=True))


def downgrade():
    op.drop_column("citizen_personal_data", "birth_date")
