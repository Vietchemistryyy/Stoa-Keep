"""Tạo bảng expense (#28).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-21 08:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    # batch_alter_table: SQLite không hỗ trợ ALTER TABLE ADD CONSTRAINT, Alembic tạo lại bảng
    with op.batch_alter_table("expense_category") as batch:
        batch.create_unique_constraint("expense_category_id_user_id_key", ["id", "user_id"])

    op.create_table(
        "expense",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column(
            "user_id", BigIntegerId, sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("category_id", BigIntegerId, nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("spent_on", sa.Date(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("amount_minor > 0", name="expense_amount_minor_positive"),
        sa.ForeignKeyConstraint(
            ["category_id", "user_id"],
            ["expense_category.id", "expense_category.user_id"],
            name="expense_category_id_user_id_fkey",
        ),
    )
    op.create_index("expense_user_id_spent_on_idx", "expense", ["user_id", "spent_on"])


def downgrade() -> None:
    op.drop_index("expense_user_id_spent_on_idx", table_name="expense")
    op.drop_table("expense")
    with op.batch_alter_table("expense_category") as batch:
        batch.drop_constraint("expense_category_id_user_id_key", type_="unique")
