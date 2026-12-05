"""Stage 155: backfill NULL allowed_ip_mask to '*.*.*.*' and enforce NOT NULL."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260503_000013"
down_revision = "20260502_000012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE service_bearer_tokens SET allowed_ip_mask = '*.*.*.*' "
        "WHERE allowed_ip_mask IS NULL"
    )
    with op.batch_alter_table("service_bearer_tokens") as batch:
        batch.alter_column(
            "allowed_ip_mask",
            existing_type=sa.String(64),
            nullable=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("service_bearer_tokens") as batch:
        batch.alter_column(
            "allowed_ip_mask",
            existing_type=sa.String(64),
            nullable=True,
        )
