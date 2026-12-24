"""Tạo bảng người được nhắc tên trong tin nhắn nhóm (#158).

Revision ID: 0030
Revises: 0027
Create Date: 2026-12-24 16:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030"
down_revision: str | Sequence[str] | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "group_message_mention",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column(
            "user_id", BigIntegerId, sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "message_id",
            BigIntegerId,
            sa.ForeignKey("group_message.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "message_id", "user_id", name="group_message_mention_message_id_user_id_key"
        ),
    )
    op.create_index("group_message_mention_user_id_idx", "group_message_mention", ["user_id"])


def downgrade() -> None:
    op.drop_table("group_message_mention")
