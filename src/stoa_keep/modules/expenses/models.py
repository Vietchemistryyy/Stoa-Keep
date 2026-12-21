"""Bảng của module chi tiêu. Chỉ code trong `modules/expenses/` được đọc, ghi các bảng này."""

from sqlalchemy import Index, UniqueConstraint
from sqlmodel import Field

from stoa_keep.core.db import TimestampedModel, id_field, user_id_field


class ExpenseCategory(TimestampedModel, table=True):
    """Danh mục chi tiêu của một user. Không xóa được, chỉ ẩn (`is_archived`), để khoản chi cũ
    không mất nhãn và thống kê tháng cũ vẫn đúng."""

    __tablename__ = "expense_category"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="expense_category_user_id_name_key"),
        Index("expense_category_user_id_sort_order_idx", "user_id", "sort_order"),
    )

    id: int | None = id_field()
    user_id: int = user_id_field()
    name: str = Field(max_length=50, nullable=False)
    sort_order: int = Field(default=0, nullable=False)
    is_archived: bool = Field(default=False, nullable=False)
