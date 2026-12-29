"""Tạo bảng ghi ai đã chặn ai (#288).

Revision ID: 0047
Revises: 0045
Create Date: 2026-12-29 09:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0047"
down_revision: str | Sequence[str] | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "user_block",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column(
            "user_id", BigIntegerId, sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "blocked_user_id",
            BigIntegerId,
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("pair_key", sa.String(length=41), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("pair_key", "user_id", name="user_block_pair_key_user_id_key"),
    )
    op.create_index("user_block_user_id_idx", "user_block", ["user_id"])
    op.create_index("user_block_blocked_user_id_idx", "user_block", ["blocked_user_id"])


def downgrade() -> None:
    op.drop_table("user_block")
