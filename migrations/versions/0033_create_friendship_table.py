"""Tạo bảng lời mời kết bạn và quan hệ bạn bè (#174).

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-25 03:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033"
down_revision: str | Sequence[str] | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "friendship",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column(
            "user_id", BigIntegerId, sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "receiver_id",
            BigIntegerId,
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("pair_key", sa.String(length=41), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("pair_key", name="friendship_pair_key_key"),
    )
    op.create_index("friendship_user_id_idx", "friendship", ["user_id"])
    op.create_index("friendship_receiver_id_idx", "friendship", ["receiver_id"])


def downgrade() -> None:
    op.drop_table("friendship")
