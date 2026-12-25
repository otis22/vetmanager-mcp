"""Remember potentially dispatched GoodTag creations across workers."""

from alembic import op
import sqlalchemy as sa

revision = "20261225_000035"
down_revision = "20261201_000034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "good_combination_attempts",
        sa.Column("name_digest", sa.String(64), primary_key=True),
        sa.Column("attempt_id", sa.String(36), nullable=False),
        sa.Column("context_digest", sa.String(64), nullable=False),
        sa.Column("owner_digest", sa.String(64), nullable=False),
        sa.Column("tag_id", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("good_combination_attempts")
