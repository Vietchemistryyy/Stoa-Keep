"""Logic nghiệp vụ của module chi tiêu. Không biết gì về HTTP.

Quy tắc sở hữu (ADR-0007): mọi hàm nhận `user_id`; mọi truy vấn theo `id` đều kèm `user_id`.
Bản ghi của user khác được đối xử như không tồn tại (`...NotFoundError`, router trả 404).
"""

from sqlmodel import Session, func, select

from stoa_keep.core.users import User
from stoa_keep.modules.expenses.models import ExpenseCategory

DEFAULT_CATEGORY_NAMES = [
    "Ăn uống",
    "Đi lại",
    "Nhà ở",
    "Mua sắm",
    "Sức khỏe",
    "Giải trí",
    "Học tập",
    "Khác",
]


class ExpenseError(ValueError):
    """Lỗi nghiệp vụ của module chi tiêu; thông báo viết cho người dùng đọc."""


class CategoryNotFoundError(ExpenseError):
    def __init__(self) -> None:
        super().__init__("Không tìm thấy danh mục")


class DuplicateCategoryNameError(ExpenseError):
    def __init__(self, name: str) -> None:
        super().__init__(f"Đã có danh mục tên {name!r}")


# ---------- Danh mục ----------


def create_default_categories(session: Session, user: User) -> None:
    """Hook chạy khi tạo user (đăng ký trong main.py). Không commit: `create_user` commit chung."""
    for position, name in enumerate(DEFAULT_CATEGORY_NAMES):
        session.add(ExpenseCategory(user_id=user.id, name=name, sort_order=position))


def list_categories(
    session: Session, user_id: int, *, include_archived: bool = False
) -> list[ExpenseCategory]:
    query = select(ExpenseCategory).where(ExpenseCategory.user_id == user_id)
    if not include_archived:
        query = query.where(ExpenseCategory.is_archived == False)  # noqa: E712 (cú pháp SQLAlchemy)
    query = query.order_by(ExpenseCategory.sort_order, ExpenseCategory.id)
    return list(session.exec(query).all())


def get_category(session: Session, user_id: int, category_id: int) -> ExpenseCategory:
    category = session.exec(
        select(ExpenseCategory).where(
            ExpenseCategory.id == category_id, ExpenseCategory.user_id == user_id
        )
    ).first()
    if category is None:
        raise CategoryNotFoundError()
    return category


def _ensure_name_is_free(
    session: Session, user_id: int, name: str, except_id: int | None = None
) -> None:
    """Báo lỗi nếu user đã có danh mục cùng tên, không phân biệt hoa thường ("Ăn uống", "ăn uống").

    So sánh trong Python bằng `casefold()` vì `lower()` của SQLite không xử lý chữ có dấu.
    Một user chỉ có vài chục danh mục nên đọc hết lên là đủ nhanh.
    """
    query = select(ExpenseCategory.id, ExpenseCategory.name).where(
        ExpenseCategory.user_id == user_id
    )
    for existing_id, existing_name in session.exec(query).all():
        if existing_id != except_id and existing_name.casefold() == name.casefold():
            raise DuplicateCategoryNameError(name)


def create_category(session: Session, user_id: int, name: str) -> ExpenseCategory:
    name = name.strip()
    _ensure_name_is_free(session, user_id, name)
    last_position = session.exec(
        select(func.max(ExpenseCategory.sort_order)).where(ExpenseCategory.user_id == user_id)
    ).one()
    category = ExpenseCategory(user_id=user_id, name=name, sort_order=(last_position or 0) + 1)
    session.add(category)
    session.commit()
    session.refresh(category)
    return category


def rename_category(
    session: Session, user_id: int, category_id: int, new_name: str
) -> ExpenseCategory:
    category = get_category(session, user_id, category_id)
    new_name = new_name.strip()
    _ensure_name_is_free(session, user_id, new_name, except_id=category.id)
    category.name = new_name
    session.add(category)
    session.commit()
    session.refresh(category)
    return category


def set_category_archived(
    session: Session, user_id: int, category_id: int, archived: bool
) -> ExpenseCategory:
    """Ẩn hoặc hiện lại danh mục. Danh mục ẩn không hiện khi ghi khoản chi mới."""
    category = get_category(session, user_id, category_id)
    category.is_archived = archived
    session.add(category)
    session.commit()
    session.refresh(category)
    return category
