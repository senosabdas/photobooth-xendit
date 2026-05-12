"""Add session_token to mediaitems.

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-05-07

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e5f6a7b8c9d0"
down_revision: str | None = "d4e5f6a7b8c9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("mediaitems", sa.Column("session_token", sa.String(), nullable=True))
    op.create_index("ix_mediaitems_session_token", "mediaitems", ["session_token"])


def downgrade() -> None:
    op.drop_index("ix_mediaitems_session_token", table_name="mediaitems")
    op.drop_column("mediaitems", "session_token")
