"""Thêm các lựa chọn thông báo: tạm im, ẩn nội dung tin, tắt từng cuộc trò chuyện, góp ý có kết quả.

Revision ID: 0029
Revises: 0026
Create Date: 2026-12-24 15:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | Sequence[str] | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "user",
        sa.Column("shows_message_preview", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column("user", sa.Column("push_paused_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "group_membership",
        sa.Column("is_muted", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "feedback_message",
        sa.Column("has_unseen_result", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("feedback_message", "has_unseen_result")
    op.drop_column("group_membership", "is_muted")
    op.drop_column("user", "push_paused_until")
    op.drop_column("user", "shows_message_preview")
