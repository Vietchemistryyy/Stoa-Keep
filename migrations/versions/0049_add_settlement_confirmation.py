"""Lưu lúc người nhận xác nhận đã nhận tiền của một lần trả nợ (ADR-0053).

Lần trả đã có từ trước được coi là đã xác nhận, để không ai bị hỏi lại chuyện cũ.

Revision ID: 0049
Revises: 0046
Create Date: 2026-12-29 02:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0049"
down_revision: str | Sequence[str] | None = "0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "group_expense",
        sa.Column("received_confirmed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute("UPDATE group_expense SET received_confirmed_at = created_at WHERE is_settlement")


def downgrade() -> None:
    op.drop_column("group_expense", "received_confirmed_at")
