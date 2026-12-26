"""Protect unresolved sale-setting writes across workers and restarts."""

from alembic import op
import sqlalchemy as sa

revision = "20261226_000036"
down_revision = "20261225_000035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sale_setting_attempts",
        sa.Column("resource_digest", sa.String(64), primary_key=True),
        sa.Column("attempt_id", sa.String(36), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("expected_digest", sa.String(64), nullable=False),
        sa.Column("expected_catalogue_digest", sa.String(64), nullable=True),
        sa.Column("before_digest", sa.String(64), nullable=True),
        sa.Column("uncertain", sa.Boolean(), nullable=False),
        sa.Column("acknowledged", sa.Boolean(), nullable=False),
        sa.Column("dispatched", sa.Boolean(), nullable=False),
        sa.Column("reserved_until", sa.Integer(), nullable=False),
        sa.Column("terminal_status", sa.Integer(), nullable=True),
        sa.Column("terminal_receipt", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("sale_setting_attempts")
