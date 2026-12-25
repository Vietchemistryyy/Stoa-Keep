"""Tắt thông báo có giờ hết cho từng cuộc trò chuyện, và tạm im tới khi tự bật lại (ADR-0045).

Revision ID: 0040
Revises: 0037
Create Date: 2026-12-25 15:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0040"
down_revision: str | Sequence[str] | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "group_membership", sa.Column("muted_until", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "user",
        sa.Column(
            "is_push_paused_indefinitely",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("user", "is_push_paused_indefinitely")
    op.drop_column("group_membership", "muted_until")
