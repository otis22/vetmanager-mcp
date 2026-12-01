"""Store the owner's private feedback reply."""

from alembic import op
import sqlalchemy as sa

revision = "20261201_000034"
down_revision = "20261026_000033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_feedback_reports", sa.Column("reply", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("agent_feedback_reports", "reply")
