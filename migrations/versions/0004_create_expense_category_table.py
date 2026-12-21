"""Tạo bảng expense_category (#27).

Danh mục mặc định của mỗi user được tạo bằng code lúc tạo user (hook trong main.py), không tạo ở
migration, vì migration chạy một lần còn user được tạo về sau.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-21 07:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "expense_category",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column(
            "user_id", BigIntegerId, sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("is_archived", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("user_id", "name", name="expense_category_user_id_name_key"),
    )
    op.create_index(
        "expense_category_user_id_sort_order_idx", "expense_category", ["user_id", "sort_order"]
    )


def downgrade() -> None:
    op.drop_index("expense_category_user_id_sort_order_idx", table_name="expense_category")
    op.drop_table("expense_category")
