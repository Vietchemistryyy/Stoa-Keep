"""Thêm lựa chọn ẩn trạng thái hoạt động của mình (#195).

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-25 11:40:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | Sequence[str] | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "user",
        sa.Column("shows_activity_status", sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("user", "shows_activity_status")
