"""Add payments table for Xendit paywall.

Revision ID: a1b2c3d4e5f6
Revises: 24456e322528
Create Date: 2026-03-20

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: str | None = "24456e322528"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "payments",
        sa.Column("id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("mediaitem_id", sa.UUID(as_uuid=True), sa.ForeignKey("mediaitems.id"), nullable=False),
        sa.Column("xendit_invoice_id", sa.String(), nullable=False),
        sa.Column("payment_url", sa.String(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("xendit_invoice_id"),
    )
    op.create_index("ix_payments_mediaitem_id", "payments", ["mediaitem_id"])
    op.create_index("ix_payments_xendit_invoice_id", "payments", ["xendit_invoice_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_payments_xendit_invoice_id", table_name="payments")
    op.drop_index("ix_payments_mediaitem_id", table_name="payments")
    op.drop_table("payments")
