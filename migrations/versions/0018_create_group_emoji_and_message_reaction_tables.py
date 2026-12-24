"""Tạo bảng group_emoji và message_reaction (#101).

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-24 10:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | Sequence[str] | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "group_emoji",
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
        sa.Column("name", sa.String(length=30), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("content_type", sa.String(length=20), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("group_id", "name", name="group_emoji_group_id_name_key"),
    )
    op.create_index("group_emoji_user_id_idx", "group_emoji", ["user_id"])
    op.create_table(
        "message_reaction",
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
        sa.Column("emoji_name", sa.String(length=30), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "message_id",
            "user_id",
            "emoji_name",
            name="message_reaction_message_id_user_id_emoji_name_key",
        ),
    )


def downgrade() -> None:
    op.drop_table("message_reaction")
    op.drop_table("group_emoji")
