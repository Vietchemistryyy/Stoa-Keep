"""Logic nghiệp vụ của module chi tiêu. Không biết gì về HTTP.

Quy tắc sở hữu (ADR-0007): mọi hàm nhận `user_id`; mọi truy vấn theo `id` đều kèm `user_id`.
Bản ghi của user khác được đối xử như không tồn tại (`...NotFoundError`, router trả 404).
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlmodel import Session, col, func, select, update

from stoa_keep.core.clock import utc_now
from stoa_keep.core.daily_review import DailyReviewSection
from stoa_keep.core.home_cards import HomeCard
from stoa_keep.core.journey import JourneyFigure
from stoa_keep.core.money import Money, format_money, sum_money
from stoa_keep.core.users import User, logical_today_for
from stoa_keep.modules.expenses.category_icons import CATEGORY_ICONS
from stoa_keep.modules.expenses.models import Expense, ExpenseCategory

DEFAULT_CATEGORIES = {  # tên và hình
    "Ăn uống": "food",
    "Đi lại": "transport",
    "Nhà ở": "home",
    "Mua sắm": "shopping",
    "Sức khỏe": "health",
    "Giải trí": "entertainment",
    "Học tập": "study",
    "Khác": "other",
}


REVIEW_SECTION = DailyReviewSection(
    key="expenses",
    title="Chi tiêu",
    order=10,
    partial_path="/expenses/partials/daily-summary",
)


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


class FallbackCategoryError(ExpenseError):
    def __init__(self) -> None:
        super().__init__("Danh mục Khác không ẩn được")


class BuiltinCategoryError(ExpenseError):
    def __init__(self) -> None:
        super().__init__("Danh mục có sẵn không đổi tên hay xóa được")


class UnknownCategoryIconError(ExpenseError):
    def __init__(self) -> None:
        super().__init__("Hãy chọn một hình trong danh sách")


class ReplacementRequiredError(ExpenseError):
    def __init__(self) -> None:
        super().__init__("Hãy chọn danh mục sẽ nhận các khoản chi này")


class ExpenseNotFoundError(ExpenseError):
    def __init__(self) -> None:
        super().__init__("Không tìm thấy khoản chi")


# ---------- Danh mục ----------


def create_default_categories(session: Session, user: User) -> None:
    """Hook chạy khi tạo user (đăng ký trong main.py). Không commit: `create_user` commit chung."""
    for position, (name, icon) in enumerate(DEFAULT_CATEGORIES.items()):
        session.add(
            ExpenseCategory(
                user_id=user.id,
                name=name,
                sort_order=position,
                icon=icon,
                is_builtin=True,
                is_fallback=name == "Khác",
            )
        )


def list_categories(
    session: Session, user_id: int, *, include_archived: bool = False
) -> list[ExpenseCategory]:
    """Theo thứ tự thêm vào, riêng "Khác" luôn ở cuối dù có thêm bao nhiêu danh mục."""
    query = select(ExpenseCategory).where(ExpenseCategory.user_id == user_id)
    if not include_archived:
        query = query.where(ExpenseCategory.is_archived == False)  # noqa: E712 (cú pháp SQLAlchemy)
    query = query.order_by(
        col(ExpenseCategory.is_fallback),
        col(ExpenseCategory.sort_order),
        col(ExpenseCategory.id),
    )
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


def get_editable_category(session: Session, user_id: int, category_id: int) -> ExpenseCategory:
    """Danh mục do user tự thêm, được đổi tên và xóa; báo lỗi nếu là danh mục có sẵn."""
    category = get_category(session, user_id, category_id)
    if category.is_builtin:
        raise BuiltinCategoryError()
    return category


def _ensure_name_is_free(
    session: Session, user_id: int, name: str, except_id: int | None = None
) -> None:
    """Báo lỗi nếu user đã có danh mục cùng tên, không phân biệt hoa thường ("Ăn uống", "ăn uống").

    So sánh trong Python bằng `casefold()` vì `lower()` của SQLite không xử lý chữ có dấu.
    Một user chỉ có vài chục danh mục nên đọc hết lên là đủ nhanh.

    Khóa danh mục "Khác" tới khi commit, để hai yêu cầu gửi cùng lúc phải lần lượt kiểm tra. Tên
    được mã hóa nên không dùng ràng buộc UNIQUE thay cho việc này được.
    """
    session.exec(
        select(ExpenseCategory.id)
        .where(ExpenseCategory.user_id == user_id, col(ExpenseCategory.is_fallback))
        .with_for_update()
    ).all()
    query = select(ExpenseCategory.id, ExpenseCategory.name).where(
        ExpenseCategory.user_id == user_id
    )
    for existing_id, existing_name in session.exec(query).all():
        if existing_id != except_id and existing_name.casefold() == name.casefold():
            raise DuplicateCategoryNameError(name)


def _ensure_icon_exists(icon: str) -> None:
    if icon not in CATEGORY_ICONS:
        raise UnknownCategoryIconError()


def create_category(
    session: Session, user_id: int, name: str, icon: str = "tag"
) -> ExpenseCategory:
    name = name.strip()
    _ensure_icon_exists(icon)
    _ensure_name_is_free(session, user_id, name)
    last_position = session.exec(
        select(func.max(ExpenseCategory.sort_order)).where(ExpenseCategory.user_id == user_id)
    ).one()
    category = ExpenseCategory(
        user_id=user_id, name=name, icon=icon, sort_order=(last_position or 0) + 1
    )
    session.add(category)
    session.commit()
    session.refresh(category)
    return category


def update_category(
    session: Session, user_id: int, category_id: int, new_name: str, icon: str | None = None
) -> ExpenseCategory:
    """Đổi tên và hình của danh mục tự thêm. `icon` là None thì giữ hình đang có."""
    category = get_editable_category(session, user_id, category_id)
    new_name = new_name.strip()
    _ensure_name_is_free(session, user_id, new_name, except_id=category.id)
    if icon is not None:
        _ensure_icon_exists(icon)
        category.icon = icon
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
    if category.is_fallback:
        raise FallbackCategoryError()
    category.is_archived = archived
    session.add(category)
    session.commit()
    session.refresh(category)
    return category


def count_expenses_by_category(session: Session, user_id: int) -> dict[int, int]:
    """Số khoản chi của từng danh mục; danh mục chưa có khoản nào thì không có trong kết quả."""
    query = (
        select(Expense.category_id, func.count())
        .where(Expense.user_id == user_id)
        .group_by(col(Expense.category_id))
    )
    return dict(session.exec(query).all())


def list_replacement_categories(
    session: Session, user_id: int, category_id: int
) -> list[ExpenseCategory]:
    """Nơi có thể chuyển khoản chi tới khi xóa danh mục `category_id`; "Khác" ở cuối."""
    return [
        category for category in list_categories(session, user_id) if category.id != category_id
    ]


def delete_category(
    session: Session, user_id: int, category_id: int, replacement_id: int | None = None
) -> None:
    """Xóa danh mục, không bao giờ xóa khoản chi theo.

    Còn khoản chi thì phải chỉ rõ `replacement_id` để chuyển chúng tới, trong cùng một transaction.
    """
    category = get_editable_category(session, user_id, category_id)
    if count_expenses_by_category(session, user_id).get(category_id, 0) > 0:
        replacements = list_replacement_categories(session, user_id, category_id)
        if replacement_id not in [replacement.id for replacement in replacements]:
            raise ReplacementRequiredError()
        session.exec(
            update(Expense)
            .where(col(Expense.user_id) == user_id, col(Expense.category_id) == category_id)
            .values(category_id=replacement_id)
        )
    session.delete(category)
    session.commit()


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
    return _add_expense(session, user, category, draft, now)


def restore_expense(
    session: Session, user: User, draft: ExpenseDraft, created_at: datetime
) -> Expense:
    """Ghi lại khoản chi vừa xóa khi người dùng bấm "Hoàn tác".

    Khác với ghi mới: danh mục đã ẩn vẫn được, vì khoản chi cũ vốn thuộc danh mục đó. `created_at`
    là lúc ghi khoản chi gốc: đã có khoản chi mang đúng thời điểm này nghĩa là đã hoàn tác rồi, nên
    yêu cầu gửi lặp không tạo thêm bản nữa.
    """
    category = get_category(session, user.id, draft.category_id)
    # Khóa dòng danh mục để hai yêu cầu gửi cùng lúc phải lần lượt kiểm tra
    session.refresh(category, with_for_update=True)
    restored = session.exec(
        select(Expense).where(Expense.user_id == user.id, Expense.created_at == created_at)
    ).first()
    return restored or _add_expense(session, user, category, draft, created_at=created_at)


def _add_expense(
    session: Session,
    user: User,
    category: ExpenseCategory,
    draft: ExpenseDraft,
    now: datetime | None = None,
    created_at: datetime | None = None,
) -> Expense:
    expense = Expense(
        user_id=user.id,
        category_id=category.id,
        amount_minor=draft.amount.amount_minor,
        currency=draft.amount.currency,
        spent_on=draft.spent_on or logical_today_for(user, now),
        note=_clean_note(draft.note),
        created_at=created_at or utc_now(),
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
    """Xóa hẳn (system design 5.8). Hỏi lại hoặc cho hoàn tác là việc của giao diện."""
    session.delete(get_expense(session, user_id, expense_id))
    session.commit()


def list_recent_expenses(session: Session, user_id: int, limit: int = 20) -> list[Expense]:
    """Các khoản chi mới ghi gần đây, mới nhất trước."""
    query = (
        select(Expense)
        .where(Expense.user_id == user_id)
        .order_by(col(Expense.spent_on).desc(), col(Expense.id).desc())
        .limit(limit)
    )
    return list(session.exec(query).all())


# ---------- Danh sách và tổng (EXP-04) ----------


@dataclass(frozen=True)
class DaySummary:
    day: date
    expenses: list[Expense]
    totals: list[Money]  # một tổng cho mỗi loại tiền, vì không cộng VND với USD


@dataclass(frozen=True)
class MonthSummary:
    first_day: date
    days: list[DaySummary]  # chỉ những ngày có khoản chi, ngày mới nhất trước
    totals: list[Money]

    @property
    def previous_month(self) -> date:
        return (self.first_day - timedelta(days=1)).replace(day=1)

    @property
    def next_month(self) -> date:
        return (self.first_day + timedelta(days=31)).replace(day=1)


def totals_by_currency(expenses: Iterable[Expense]) -> list[Money]:
    """Cộng tiền theo từng loại tiền bằng `Money` (số nguyên), trả về danh sách sắp theo mã tiền."""
    groups: dict[str, list[Money]] = defaultdict(list)
    for expense in expenses:
        groups[expense.currency].append(expense_money(expense))
    return [sum_money(groups[currency], currency) for currency in sorted(groups)]


def list_expenses_between(
    session: Session, user_id: int, start: date, end_exclusive: date
) -> list[Expense]:
    """Khoản chi có `start <= spent_on < end_exclusive`, mới nhất trước.

    Dùng khoảng nửa mở `[start, end)` thay cho `BETWEEN`: tháng nào cũng chỉ cần "ngày đầu tháng
    này" và "ngày đầu tháng sau", không phải tính tháng có 28, 30 hay 31 ngày.
    """
    query = (
        select(Expense)
        .where(
            Expense.user_id == user_id,
            Expense.spent_on >= start,
            Expense.spent_on < end_exclusive,
        )
        .order_by(col(Expense.spent_on).desc(), col(Expense.id).desc())
    )
    return list(session.exec(query).all())


def day_summary(session: Session, user_id: int, day: date) -> DaySummary:
    expenses = list_expenses_between(session, user_id, day, day + timedelta(days=1))
    return DaySummary(day=day, expenses=expenses, totals=totals_by_currency(expenses))


def month_summary(session: Session, user_id: int, year: int, month: int) -> MonthSummary:
    first_day = date(year, month, 1)
    next_first_day = (first_day + timedelta(days=31)).replace(day=1)
    expenses = list_expenses_between(session, user_id, first_day, next_first_day)
    return MonthSummary(
        first_day=first_day, days=group_by_day(expenses), totals=totals_by_currency(expenses)
    )


def group_by_day(expenses: Iterable[Expense]) -> list[DaySummary]:
    """`expenses` phải sắp mới nhất trước; các ngày và khoản chi trong ngày giữ thứ tự đó."""
    expenses_by_day: dict[date, list[Expense]] = defaultdict(list)
    for expense in expenses:
        expenses_by_day[expense.spent_on].append(expense)
    return [
        DaySummary(day=day, expenses=items, totals=totals_by_currency(items))
        for day, items in expenses_by_day.items()
    ]


# ---------- Thống kê tháng (EXP-05) ----------


@dataclass(frozen=True)
class CategoryShare:
    """`difference` so với cùng khoảng ngày của tháng trước như `MonthStatistics.difference`."""

    category_id: int
    name: str
    icon: str
    total: Money
    percent: int
    difference: Money | None = None


@dataclass(frozen=True)
class DayPace:
    day: date
    spent: Money
    running_total: Money  # tổng từ đầu tháng tới hết ngày này


@dataclass(frozen=True)
class MonthStatistics:
    """`days` dừng ở hôm nay nếu tháng chưa hết. `difference` là phần chi nhiều hơn (âm là ít hơn)
    so với tháng trước tính tới cùng ngày; None khi không có gì để so."""

    shares: list[CategoryShare]
    days: list[DayPace]
    previous_days: list[DayPace]
    difference: Money | None
    is_whole_month: bool


def _percent(part: Money, whole: Money) -> int:
    """Phần trăm làm tròn bằng số nguyên; có tiêu thì ít nhất là 1 để không hiện thành 0%."""
    if part.amount_minor == 0:
        return 0
    return max(1, (part.amount_minor * 200 + whole.amount_minor) // (whole.amount_minor * 2))


def _totals_by_category(
    summary: MonthSummary, currency: str, last_day: date | None = None
) -> dict[int, Money]:
    """Tổng của từng danh mục có chi, tính tới hết `last_day` (None là cả tháng)."""
    amounts_by_category: dict[int, list[Money]] = defaultdict(list)
    for day in summary.days:
        if last_day is None or day.day <= last_day:
            for expense in day.expenses:
                if expense.currency == currency:
                    amounts_by_category[expense.category_id].append(expense_money(expense))
    return {
        category_id: sum_money(amounts, currency)
        for category_id, amounts in amounts_by_category.items()
    }


def _category_shares(
    totals: dict[int, Money],
    previous_totals: dict[int, Money] | None,
    categories: list[ExpenseCategory],
    currency: str,
) -> list[CategoryShare]:
    """Nhiều nhất trước, riêng "Khác" luôn ở cuối. `previous_totals` là None nếu không có gì để so.

    Danh mục chỉ có chi ở tháng trước vẫn được kể, với tổng là 0, để các chênh lệch cộng lại đúng
    bằng chênh lệch của cả tháng. Tháng chưa chi gì thì không có dòng nào.
    """
    if not totals:
        return []
    zero = Money.zero(currency)
    month_total = sum_money(totals.values(), currency)
    shares = []
    for category in sorted(
        categories,
        key=lambda item: (item.is_fallback, -totals.get(item.id, zero).amount_minor),
    ):
        if category.id in totals or category.id in (previous_totals or {}):
            total = totals.get(category.id, zero)
            difference = (
                None if previous_totals is None else total - previous_totals.get(category.id, zero)
            )
            shares.append(
                CategoryShare(
                    category.id,
                    category.name,
                    category.icon,
                    total,
                    _percent(total, month_total),
                    difference,
                )
            )
    return shares


def _running_totals(summary: MonthSummary, currency: str, last_day: date) -> list[DayPace]:
    spent_by_day = {
        item.day: total
        for item in summary.days
        for total in item.totals
        if total.currency == currency
    }
    pace = []
    running_total = Money.zero(currency)
    day = summary.first_day
    while day <= last_day:
        spent = spent_by_day.get(day, Money.zero(currency))
        running_total += spent
        pace.append(DayPace(day, spent, running_total))
        day += timedelta(days=1)
    return pace


def month_statistics(
    summary: MonthSummary,
    previous: MonthSummary,
    categories: list[ExpenseCategory],
    currency: str,
    today: date,
) -> MonthStatistics:
    """Chi tiêu của một tháng theo danh mục và cộng dồn theo ngày, so với tháng trước.

    Chỉ tính các khoản bằng `currency`, vì không cộng được các loại tiền khác nhau.
    """
    month_end = summary.next_month - timedelta(days=1)
    # Khoản chi ghi cho ngày sắp tới vẫn nằm trong tổng tháng, nên đường cộng dồn phải đi tới đó
    last_day = min(month_end, max([today, *(item.day for item in summary.days)]))
    days = _running_totals(summary, currency, last_day)
    previous_days = _running_totals(previous, currency, summary.first_day - timedelta(days=1))
    is_whole_month = last_day == month_end
    difference = None
    previous_totals = None
    if days and previous_days[-1].running_total > Money.zero(currency):
        compared_index = -1 if is_whole_month else min(len(days), len(previous_days)) - 1
        compared_day = previous_days[compared_index]
        difference = days[-1].running_total - compared_day.running_total
        previous_totals = _totals_by_category(previous, currency, compared_day.day)
    return MonthStatistics(
        shares=_category_shares(
            _totals_by_category(summary, currency),
            previous_totals,
            categories,
            currency,
        ),
        days=days,
        previous_days=previous_days,
        difference=difference,
        is_whole_month=is_whole_month,
    )


def spending_between(session: Session, user: User, start: date, end_exclusive: date) -> list[Money]:
    """Tổng chi trong khoảng ngày; chưa tiêu gì thì là 0 theo loại tiền của user."""
    expenses = list_expenses_between(session, user.id, start, end_exclusive)
    return totals_by_currency(expenses) or [Money.zero(user.default_currency)]


def journey_figure(session: Session, user: User) -> JourneyFigure:
    """Con số chi tiêu trong hồ sơ, đăng ký trong main.py."""
    count = session.exec(
        select(func.count(col(Expense.spent_on).distinct())).where(Expense.user_id == user.id)
    ).one()
    return JourneyFigure(count, "ngày có ghi chi tiêu")


def home_card(session: Session, user: User) -> HomeCard:
    """Thẻ chi tiêu trên trang chủ, đăng ký trong main.py."""
    today = logical_today_for(user)
    first_day = today.replace(day=1)
    next_month = (first_day + timedelta(days=31)).replace(day=1)
    periods = [
        ("Hôm nay", today, today + timedelta(days=1)),
        ("Tháng này", first_day, next_month),
    ]
    return HomeCard(
        title="Chi tiêu",
        tagline="Tiêu gì ghi nấy, chỉ mất vài giây.",
        path="/expenses",
        figures=[
            (label, " + ".join(map(format_money, spending_between(session, user, start, end))))
            for label, start, end in periods
        ],
    )
