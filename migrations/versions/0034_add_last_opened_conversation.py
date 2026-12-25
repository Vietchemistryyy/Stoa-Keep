"""Thêm cột lần gần nhất mở cuộc trò chuyện (#180).

Revision ID: 0034
Revises: 0032
Create Date: 2026-12-25 10:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | Sequence[str] | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "group_membership", sa.Column("last_opened_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("group_membership", "last_opened_at")
