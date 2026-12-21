"""Logic nghiệp vụ của module chi tiêu. Không biết gì về HTTP.

Quy tắc sở hữu (ADR-0007): mọi hàm nhận `user_id`; mọi truy vấn theo `id` đều kèm `user_id`.
Bản ghi của user khác được đối xử như không tồn tại (`...NotFoundError`, router trả 404).
"""

from dataclasses import dataclass
from datetime import date, datetime

from sqlmodel import Session, func, select

from stoa_keep.core.money import Money
from stoa_keep.core.users import User, logical_today_for
from stoa_keep.modules.expenses.models import Expense, ExpenseCategory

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


class CategoryArchivedError(ExpenseError):
    def __init__(self) -> None:
        super().__init__("Danh mục này đã ẩn, hãy chọn danh mục khác hoặc hiện lại nó")


class ExpenseNotFoundError(ExpenseError):
    def __init__(self) -> None:
        super().__init__("Không tìm thấy khoản chi")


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


# ---------- Khoản chi ----------


@dataclass(frozen=True)
class ExpenseDraft:
    """Dữ liệu một khoản chi đã qua kiểm tra định dạng (router dựng từ form)."""

    category_id: int
    amount: Money
    note: str | None = None
    spent_on: date | None = None  # None: dùng ngày logic hôm nay của user


def expense_money(expense: Expense) -> Money:
    return Money(expense.amount_minor, expense.currency)


def _usable_category(
    session: Session, user_id: int, category_id: int, current_category_id: int | None = None
) -> ExpenseCategory:
    """Danh mục phải thuộc user và chưa ẩn. Riêng khi sửa, giữ nguyên danh mục cũ đã ẩn vẫn được."""
    category = get_category(session, user_id, category_id)
    if category.is_archived and category.id != current_category_id:
        raise CategoryArchivedError()
    return category


def _clean_note(note: str | None) -> str | None:
    note = (note or "").strip()
    return note or None


def create_expense(
    session: Session, user: User, draft: ExpenseDraft, now: datetime | None = None
) -> Expense:
    """Ghi một khoản chi. Không chọn ngày thì lấy ngày logic hôm nay (0h30 sáng là hôm trước)."""
    category = _usable_category(session, user.id, draft.category_id)
    expense = Expense(
        user_id=user.id,
        category_id=category.id,
        amount_minor=draft.amount.amount_minor,
        currency=draft.amount.currency,
        spent_on=draft.spent_on or logical_today_for(user, now),
        note=_clean_note(draft.note),
    )
    session.add(expense)
    session.commit()
    session.refresh(expense)
    return expense


def get_expense(session: Session, user_id: int, expense_id: int) -> Expense:
    expense = session.exec(
        select(Expense).where(Expense.id == expense_id, Expense.user_id == user_id)
    ).first()
    if expense is None:
        raise ExpenseNotFoundError()
    return expense


def update_expense(session: Session, user_id: int, expense_id: int, draft: ExpenseDraft) -> Expense:
    """Sửa khoản chi. "Bản sau thắng" là đủ cho dữ liệu ngắn như khoản chi (system design 5.7)."""
    expense = get_expense(session, user_id, expense_id)
    category = _usable_category(
        session, user_id, draft.category_id, current_category_id=expense.category_id
    )
    expense.category_id = category.id
    expense.amount_minor = draft.amount.amount_minor
    expense.currency = draft.amount.currency
    if draft.spent_on is not None:
        expense.spent_on = draft.spent_on
    expense.note = _clean_note(draft.note)
    session.add(expense)
    session.commit()
    session.refresh(expense)
    return expense


def delete_expense(session: Session, user_id: int, expense_id: int) -> None:
    """Xóa hẳn (system design 5.8). Hỏi xác nhận là việc của giao diện."""
    session.delete(get_expense(session, user_id, expense_id))
    session.commit()


def list_recent_expenses(session: Session, user_id: int, limit: int = 20) -> list[Expense]:
    """Các khoản chi mới ghi gần đây, mới nhất trước."""
    query = (
        select(Expense)
        .where(Expense.user_id == user_id)
        .order_by(Expense.spent_on.desc(), Expense.id.desc())
        .limit(limit)
    )
    return list(session.exec(query).all())
