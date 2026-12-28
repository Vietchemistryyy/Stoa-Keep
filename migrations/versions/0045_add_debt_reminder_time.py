"""Lưu lần gần nhất mỗi người nhắc nợ trong một nhóm, để mỗi ngày chỉ nhắc được một lần.

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-28 16:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0045"
down_revision: str | Sequence[str] | None = "0044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "group_membership",
        sa.Column("debts_reminded_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("group_membership", "debts_reminded_at")
