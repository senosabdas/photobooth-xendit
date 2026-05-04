"""Add cloud_uploads table for R2 storage.

Revision ID: c3d4e5f6a7b8
Revises: a1b2c3d4e5f6
Create Date: 2026-03-31

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c3d4e5f6a7b8"
down_revision: str | None = "a1b2c3d4e5f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "cloud_uploads",
        sa.Column("id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("mediaitem_id", sa.UUID(as_uuid=True), sa.ForeignKey("mediaitems.id"), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("public_url", sa.String(), nullable=True),
        sa.Column("r2_key", sa.String(), nullable=True),
        sa.Column("error_message", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("mediaitem_id"),
    )
    op.create_index("ix_cloud_uploads_mediaitem_id", "cloud_uploads", ["mediaitem_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_cloud_uploads_mediaitem_id", table_name="cloud_uploads")
    op.drop_table("cloud_uploads")
