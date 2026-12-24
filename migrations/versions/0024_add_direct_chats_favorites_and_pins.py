"""Thêm chat riêng, cuộc trò chuyện yêu thích và tin được ghim (#131).

Lùi migration thì các cuộc chat riêng bị xóa, vì bản cũ sẽ coi chúng là nhóm và cho thêm người.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-24 14:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | Sequence[str] | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("user_group", sa.Column("direct_key", sa.String(length=41), nullable=True))
    op.create_index("user_group_direct_key_idx", "user_group", ["direct_key"], unique=True)
    op.add_column(
        "group_membership",
        sa.Column("is_favorite", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "group_message", sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.execute("DELETE FROM user_group WHERE direct_key IS NOT NULL")
    op.drop_column("group_message", "pinned_at")
    op.drop_column("group_membership", "is_favorite")
    op.drop_index("user_group_direct_key_idx", table_name="user_group")
    op.drop_column("user_group", "direct_key")
