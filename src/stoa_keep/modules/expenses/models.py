"""Bảng của module chi tiêu. Chỉ code trong `modules/expenses/` được đọc, ghi các bảng này."""

from datetime import date

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlmodel import Field

from stoa_keep.core.db import BigIntegerId, TimestampedModel, id_field, user_id_field


class ExpenseCategory(TimestampedModel, table=True):
    """Danh mục chi tiêu của một user. Không xóa được, chỉ ẩn (`is_archived`), để khoản chi cũ
    không mất nhãn và thống kê tháng cũ vẫn đúng."""

    __tablename__ = "expense_category"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="expense_category_user_id_name_key"),
        # Cho phép bảng expense trỏ khóa ngoại tới cặp (id, user_id), xem Expense bên dưới
        UniqueConstraint("id", "user_id", name="expense_category_id_user_id_key"),
        Index("expense_category_user_id_sort_order_idx", "user_id", "sort_order"),
    )

    id: int | None = id_field()
    user_id: int = user_id_field()
    name: str = Field(max_length=50, nullable=False)
    sort_order: int = Field(default=0, nullable=False)
    is_archived: bool = Field(default=False, nullable=False)


class Expense(TimestampedModel, table=True):
    """Một khoản chi. Tiền lưu bằng số nguyên theo đơn vị nhỏ nhất (ADR-0005), ngày là ngày logic.

    Khóa ngoại tới danh mục dùng cặp `(category_id, user_id)` chứ không chỉ `category_id`: nhờ vậy
    chính database không cho một khoản chi gắn vào danh mục của user khác, kể cả khi code có bug.
    Danh mục còn khoản chi thì không xóa được (chỉ ẩn).
    """

    __tablename__ = "expense"
    __table_args__ = (
        CheckConstraint("amount_minor > 0", name="expense_amount_minor_positive"),
        ForeignKeyConstraint(
            ["category_id", "user_id"],
            ["expense_category.id", "expense_category.user_id"],
            name="expense_category_id_user_id_fkey",
        ),
        Index("expense_user_id_spent_on_idx", "user_id", "spent_on"),
    )

    id: int | None = id_field()
    user_id: int = user_id_field()
    category_id: int = Field(nullable=False, sa_type=BigIntegerId)
    amount_minor: int = Field(nullable=False, sa_type=BigInteger)
    currency: str = Field(nullable=False, sa_type=String(3))
    spent_on: date = Field(nullable=False)
    note: str | None = Field(default=None, sa_type=Text)
