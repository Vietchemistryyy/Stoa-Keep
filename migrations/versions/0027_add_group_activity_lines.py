"""Thêm dòng báo trong cuộc trò chuyện (#139).

Tin đang có giữ `activity` trống, tức là tin thường. Lùi migration thì các dòng báo bị xóa, vì bản
cũ sẽ hiện chúng như tin nhắn.

Revision ID: 0027
Revises: 0024
Create Date: 2026-12-24 15:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | Sequence[str] | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.add_column("group_message", sa.Column("activity", sa.String(length=20), nullable=True))
    op.add_column("group_message", sa.Column("about_message_id", BigIntegerId, nullable=True))
    op.create_table(
        "group_activity_person",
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
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "message_id", "user_id", name="group_activity_person_message_id_user_id_key"
        ),
    )
    op.create_index("group_activity_person_user_id_idx", "group_activity_person", ["user_id"])


def downgrade() -> None:
    op.drop_table("group_activity_person")
    op.execute("DELETE FROM group_message WHERE activity IS NOT NULL")
    op.drop_column("group_message", "about_message_id")
    op.drop_column("group_message", "activity")
