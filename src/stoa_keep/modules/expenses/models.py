"""Bảng của module chi tiêu. Chỉ code trong `modules/expenses/` được đọc, ghi các bảng này."""

from datetime import date

from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    false,
    text,
)
from sqlmodel import Field

from stoa_keep.core.db import BigIntegerId, TimestampedModel, id_field, user_id_field
from stoa_keep.core.encryption import EncryptedInteger, EncryptedText


class ExpenseCategory(TimestampedModel, table=True):
    """Danh mục chi tiêu của một user.

    Danh mục có sẵn (`is_builtin`) không đổi tên hay xóa được, chỉ ẩn được. Riêng "Khác"
    (`is_fallback`, mỗi user đúng một) luôn đứng cuối và không ẩn được, nên khi xóa một danh mục
    luôn còn nơi để chuyển khoản chi của nó tới.

    Tên được mã hóa nên database không so trùng được; service giữ cho mỗi user không có
    hai tên giống nhau.
    """

    __tablename__ = "expense_category"
    __table_args__ = (
        # Cho phép bảng expense trỏ khóa ngoại tới cặp (id, user_id), xem Expense bên dưới
        UniqueConstraint("id", "user_id", name="expense_category_id_user_id_key"),
        Index("expense_category_user_id_sort_order_idx", "user_id", "sort_order"),
        Index(
            "expense_category_one_fallback_per_user_idx",
            "user_id",
            unique=True,
            postgresql_where=text("is_fallback"),
            sqlite_where=text("is_fallback"),
        ),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    name: str = Field(nullable=False, sa_type=EncryptedText)
    sort_order: int = Field(default=0, nullable=False)
    is_archived: bool = Field(default=False, nullable=False)
    is_builtin: bool = Field(
        default=False, nullable=False, sa_column_kwargs={"server_default": false()}
    )
    is_fallback: bool = Field(
        default=False, nullable=False, sa_column_kwargs={"server_default": false()}
    )
    icon: str = Field(  # `key` trong category_icons.py
        default="tag",
        max_length=20,
        nullable=False,
        sa_column_kwargs={"server_default": "tag"},
    )


class Expense(TimestampedModel, table=True):
    """Một khoản chi. Tiền lưu bằng số nguyên theo đơn vị nhỏ nhất (ADR-0005), ngày là ngày logic.

    Khóa ngoại tới danh mục dùng cặp `(category_id, user_id)` chứ không chỉ `category_id`: nhờ vậy
    chính database không cho một khoản chi gắn vào danh mục của user khác, kể cả khi code có bug.
    Danh mục còn khoản chi thì database không cho xóa; service chuyển khoản chi đi trước.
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

    id: int = id_field()
    user_id: int = user_id_field()
    category_id: int = Field(nullable=False, sa_type=BigIntegerId)
    amount_minor: int = Field(nullable=False, sa_type=EncryptedInteger)
    currency: str = Field(nullable=False, sa_type=String(3))
    spent_on: date = Field(nullable=False)
    note: str | None = Field(default=None, sa_type=EncryptedText)
