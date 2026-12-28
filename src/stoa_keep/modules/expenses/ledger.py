"""Phần sổ chi tiêu đang xem: cả tháng, một danh mục trong tháng, hoặc kết quả tìm."""

import unicodedata
from dataclasses import dataclass

from sqlmodel import Session, col, select

from stoa_keep.core.money import Money
from stoa_keep.core.people import without_accents
from stoa_keep.modules.expenses.models import Expense, ExpenseCategory
from stoa_keep.modules.expenses.service import (
    DaySummary,
    MonthSummary,
    group_by_day,
    totals_by_currency,
)


@dataclass(frozen=True)
class Ledger:
    """`count` và `totals` tính trên mọi khoản khớp, kể cả khoản chưa hiện vì quá nhiều."""

    days: list[DaySummary]
    count: int
    totals: list[Money]


def month_ledger(summary: MonthSummary, category_id: int | None = None) -> Ledger:
    expenses = [
        expense
        for day in summary.days
        for expense in day.expenses
        if category_id in (None, expense.category_id)
    ]
    return Ledger(group_by_day(expenses), len(expenses), totals_by_currency(expenses))


def search_expenses(session: Session, user_id: int, query: str, limit: int = 200) -> Ledger:
    """Khoản chi ở mọi tháng có chữ cần tìm trong ghi chú hoặc tên danh mục, mới nhất trước.

    So trong Python như tìm suy ngẫm (ADR-0023), vì database không so được chữ có dấu với chữ không
    dấu. Chữ gõ có dấu chỉ khớp đúng dấu đó.
    """
    wanted = _comparable(query)
    if not wanted:
        return Ledger([], 0, [])
    is_plain = without_accents(wanted) == wanted
    rows = session.exec(
        select(Expense, ExpenseCategory.name)
        .join(ExpenseCategory, col(Expense.category_id) == col(ExpenseCategory.id))
        .where(Expense.user_id == user_id)
        .order_by(col(Expense.spent_on).desc(), col(Expense.id).desc())
    )
    found = []
    for expense, category_name in rows:
        texts = [_comparable(expense.note or ""), _comparable(category_name)]
        if any(wanted in (without_accents(text) if is_plain else text) for text in texts):
            found.append(expense)
    return Ledger(group_by_day(found[:limit]), len(found), totals_by_currency(found))


def _comparable(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).lower().split())
