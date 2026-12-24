"""Phần chi tiêu trong file xuất dữ liệu (CORE-04), đăng ký trong main.py."""

from collections.abc import Iterator

from sqlmodel import Session, col, select

from stoa_keep.core.data_export import ExportRow, ExportTable
from stoa_keep.core.money import Money, format_plain_amount
from stoa_keep.core.users import User
from stoa_keep.modules.expenses.models import Expense, ExpenseCategory


def _category_rows(session: Session, user: User) -> Iterator[ExportRow]:
    yield from session.exec(
        select(ExpenseCategory.name, ExpenseCategory.is_builtin, ExpenseCategory.is_archived)
        .where(ExpenseCategory.user_id == user.id)
        .order_by(col(ExpenseCategory.sort_order), col(ExpenseCategory.id))
    )


def _expense_rows(session: Session, user: User) -> Iterator[ExportRow]:
    rows = session.exec(
        select(Expense, ExpenseCategory.name)
        .join(ExpenseCategory, col(ExpenseCategory.id) == col(Expense.category_id))
        .where(Expense.user_id == user.id)
        .order_by(col(Expense.spent_on), col(Expense.id))
        .execution_options(yield_per=500)
    )
    for expense, category_name in rows:
        yield (
            expense.spent_on,
            format_plain_amount(Money(expense.amount_minor, expense.currency)),
            expense.currency,
            category_name,
            expense.note,
            expense.created_at,
        )


EXPORT_TABLES = (
    ExportTable(
        name="expense_categories",
        csv_name="danh-muc-chi-tieu",
        columns={"name": "Tên", "is_builtin": "Có sẵn", "is_archived": "Đang ẩn"},
        rows=_category_rows,
    ),
    ExportTable(
        name="expenses",
        csv_name="chi-tieu",
        columns={
            "spent_on": "Ngày",
            "amount": "Số tiền",
            "currency": "Loại tiền",
            "category": "Danh mục",
            "note": "Ghi chú",
            "created_at": "Ghi lúc",
        },
        rows=_expense_rows,
    ),
)
