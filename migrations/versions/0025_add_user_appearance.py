"""Thêm giao diện mỗi người tự chọn: sáng tối, chủ đề, cỡ chữ, cảnh đứng yên (#137).

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-24 15:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025"
down_revision: str | Sequence[str] | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "user",
        sa.Column("color_mode", sa.String(length=6), server_default="light", nullable=False),
    )
    op.add_column("user", sa.Column("scene_theme_key", sa.String(length=30), nullable=True))
    op.add_column(
        "user",
        sa.Column("has_large_text", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "user",
        sa.Column("has_still_scene", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("user", "has_still_scene")
    op.drop_column("user", "has_large_text")
    op.drop_column("user", "scene_theme_key")
    op.drop_column("user", "color_mode")
