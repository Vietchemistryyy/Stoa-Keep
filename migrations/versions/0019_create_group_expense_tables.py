"""Tạo bảng group_expense và group_expense_share (#103).

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-24 11:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "group_expense",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column(
            "user_id", BigIntegerId, sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "group_id",
            BigIntegerId,
            sa.ForeignKey("user_group.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "recorded_by",
            BigIntegerId,
            sa.ForeignKey("user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=False),
        sa.Column("spent_on", sa.Date(), nullable=False),
        sa.Column("is_settlement", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("amount_minor > 0", name="group_expense_amount_minor_positive"),
    )
    op.create_index("group_expense_group_id_idx", "group_expense", ["group_id"])
    op.create_index("group_expense_user_id_idx", "group_expense", ["user_id"])
    op.create_table(
        "group_expense_share",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column(
            "user_id", BigIntegerId, sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "expense_id",
            BigIntegerId,
            sa.ForeignKey("group_expense.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "amount_minor >= 0", name="group_expense_share_amount_minor_not_negative"
        ),
        sa.UniqueConstraint(
            "expense_id", "user_id", name="group_expense_share_expense_id_user_id_key"
        ),
    )
    op.create_index("group_expense_share_user_id_idx", "group_expense_share", ["user_id"])


def downgrade() -> None:
    op.drop_table("group_expense_share")
    op.drop_table("group_expense")
