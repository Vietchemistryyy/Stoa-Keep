"""Đánh dấu danh mục có sẵn (không đổi tên, xóa được) và danh mục "Khác" (luôn cuối, không ẩn được).

Danh mục còn mang tên gốc là danh mục có sẵn; danh mục đã đổi tên là của riêng user.

Mỗi user có đúng một danh mục như vậy. User đã ẩn "Khác" thì danh mục được hiện lại; user đã đổi tên
nó thì giữ nguyên tên đã đặt và có thêm một danh mục "Khác" mới.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-22 16:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "expense_category",
        sa.Column("is_fallback", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "expense_category",
        sa.Column("is_builtin", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    # Tên chỉ khác nhau ở chữ hoa: lấy đúng "Khác" trước, rồi tới danh mục cũ nhất
    op.execute("""
        UPDATE expense_category SET is_fallback = true, is_archived = false, name = 'Khác'
        WHERE id IN (
            SELECT id FROM (
                SELECT id, row_number() OVER (
                    PARTITION BY user_id ORDER BY CASE WHEN name = 'Khác' THEN 0 ELSE 1 END, id
                ) AS position
                FROM expense_category WHERE name IN ('Khác', 'khác', 'KHÁC', 'KHác', 'kHÁC')
            ) AS candidates
            WHERE position = 1
        )
    """)
    op.execute("""
        INSERT INTO expense_category (user_id, name, sort_order, is_archived, is_fallback)
        SELECT id, 'Khác', 0, false, true FROM "user"
        WHERE id NOT IN (SELECT user_id FROM expense_category WHERE is_fallback)
    """)
    # Danh sách tên tại thời điểm viết migration, cố ý không import từ code vì code có thể đổi sau
    op.execute("""
        UPDATE expense_category SET is_builtin = true
        WHERE is_fallback OR name IN (
            'Ăn uống', 'Đi lại', 'Nhà ở', 'Mua sắm', 'Sức khỏe', 'Giải trí', 'Học tập'
        )
    """)
    op.create_index(
        "expense_category_one_fallback_per_user_idx",
        "expense_category",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("is_fallback"),
        sqlite_where=sa.text("is_fallback"),
    )


def downgrade() -> None:
    op.drop_index("expense_category_one_fallback_per_user_idx", table_name="expense_category")
    op.drop_column("expense_category", "is_builtin")
    op.drop_column("expense_category", "is_fallback")
