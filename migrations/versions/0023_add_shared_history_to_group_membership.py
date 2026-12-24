"""Thêm mốc ẩn tin cũ cho từng thành viên nhóm (#129).

Người đang ở trong nhóm nhận mốc 0, tức là vẫn đọc được mọi tin. Lùi migration thì mọi thành viên
lại đọc được mọi tin.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-24 13:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | Sequence[str] | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "group_membership",
        sa.Column("hidden_up_to_revision", sa.BigInteger(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("group_membership", "hidden_up_to_revision")
