"""Thêm hình cho danh mục chi tiêu.

Danh mục có sẵn nhận hình riêng. Danh mục user tự thêm nhận hình nhãn, user đổi được
ở trang danh mục.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-22 18:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "expense_category",
        sa.Column("icon", sa.String(length=20), server_default="tag", nullable=False),
    )
    # Danh sách tại thời điểm viết migration, cố ý không import từ code vì code có thể đổi sau
    op.execute("""
        UPDATE expense_category SET icon = CASE name
            WHEN 'Ăn uống' THEN 'food'
            WHEN 'Đi lại' THEN 'transport'
            WHEN 'Nhà ở' THEN 'home'
            WHEN 'Mua sắm' THEN 'shopping'
            WHEN 'Sức khỏe' THEN 'health'
            WHEN 'Giải trí' THEN 'entertainment'
            WHEN 'Học tập' THEN 'study'
            WHEN 'Khác' THEN 'other'
            ELSE 'tag'
        END
        WHERE is_builtin
    """)


def downgrade() -> None:
    op.drop_column("expense_category", "icon")
