"""Tạo bảng people_search_miss, đếm số lần tìm người không ra ai (ADR-0046).

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-25 17:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0041"
down_revision: str | Sequence[str] | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

big_integer_id = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "people_search_miss",
        sa.Column("id", big_integer_id, sa.Identity(always=True), primary_key=True),
        sa.Column(
            "user_id",
            big_integer_id,
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("query_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "people_search_miss_user_id_created_at_idx",
        "people_search_miss",
        ["user_id", "created_at"],
    )
    op.create_index("people_search_miss_created_at_idx", "people_search_miss", ["created_at"])


def downgrade() -> None:
    op.drop_table("people_search_miss")
