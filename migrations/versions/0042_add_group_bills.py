"""Hóa đơn nhóm: cách chia, tiền món, phần đã trả và tin nhắn hiện hóa đơn (ADR-0047).

Khoản đã có được đánh dấu `is_netted_in_group` để số nợ của chúng tính như trước.

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-25 18:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0042"
down_revision: str | Sequence[str] | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


big_integer_id = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.add_column(
        "group_expense",
        sa.Column("split_method", sa.String(10), server_default="even", nullable=False),
    )
    op.add_column(
        "group_expense",
        sa.Column("is_netted_in_group", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column("group_expense_share", sa.Column("item_minor", sa.BigInteger(), nullable=True))
    op.add_column(
        "group_expense_share", sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("group_expense_share", sa.Column("settlement_id", big_integer_id, nullable=True))
    op.create_index(
        "group_expense_share_settlement_id_idx", "group_expense_share", ["settlement_id"]
    )
    op.add_column("group_message", sa.Column("expense_id", big_integer_id, nullable=True))
    op.create_index("group_message_expense_id_idx", "group_message", ["expense_id"])


def downgrade() -> None:
    op.drop_index("group_message_expense_id_idx", "group_message")
    op.drop_column("group_message", "expense_id")
    op.drop_index("group_expense_share_settlement_id_idx", "group_expense_share")
    op.drop_column("group_expense_share", "settlement_id")
    op.drop_column("group_expense_share", "settled_at")
    op.drop_column("group_expense_share", "item_minor")
    op.drop_column("group_expense", "is_netted_in_group")
    op.drop_column("group_expense", "split_method")
