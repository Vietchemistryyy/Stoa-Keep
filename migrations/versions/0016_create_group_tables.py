"""Tạo các bảng của nhóm: user_group, group_membership, group_message (#89).

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-23 19:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def _owner(name: str, target: str) -> sa.Column:
    return sa.Column(name, BigIntegerId, sa.ForeignKey(target, ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "user_group",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("last_revision", sa.BigInteger(), nullable=False),
        *_timestamps(),
    )
    op.create_table(
        "group_membership",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        _owner("user_id", "user.id"),
        _owner("group_id", "user_group.id"),
        sa.Column("last_read_revision", sa.BigInteger(), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("user_id", "group_id", name="group_membership_user_id_group_id_key"),
    )
    op.create_index("group_membership_group_id_idx", "group_membership", ["group_id"])
    op.create_table(
        "group_message",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        _owner("user_id", "user.id"),
        _owner("group_id", "user_group.id"),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_revision", sa.BigInteger(), nullable=False),
        sa.Column("changed_revision", sa.BigInteger(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint(
            "group_id", "changed_revision", name="group_message_group_id_changed_revision_key"
        ),
    )
    op.create_index(
        "group_message_user_id_created_at_idx", "group_message", ["user_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_table("group_message")
    op.drop_table("group_membership")
    op.drop_table("user_group")
