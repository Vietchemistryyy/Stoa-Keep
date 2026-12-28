"""Hiểu một khoản chi gõ thành một dòng, ví dụ `bún bò 45k hôm qua` (EXP-01, ADR-0048).

Tách bằng quy tắc, không gọi AI: chạy ngay khi đang gõ, không tốn tiền và ghi chú không rời máy chủ.
Chỗ nào không chắc về số tiền thì báo lỗi để người dùng gõ rõ hơn, không tự chọn.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlmodel import Session, col, select

from stoa_keep.core.money import Money, MoneyError, format_amount
from stoa_keep.core.people import without_accents
from stoa_keep.core.users import User, logical_today_for
from stoa_keep.modules.expenses.models import Expense, ExpenseCategory
from stoa_keep.modules.expenses.service import (
    ExpenseDraft,
    ExpenseError,
    expense_money,
    list_categories,
)

# Từ quen thuộc của các danh mục có sẵn, xếp theo hình của danh mục. Cụm dài hơn được ưu tiên, nên
# "tiền nước" là nhà ở dù "nước" là ăn uống.
FAMILIAR_WORDS = {
    "food": "ăn, cơm, phở, bún, bánh, mì, miến, hủ tiếu, cháo, xôi, lẩu, gà, chè, kem, cà phê,"
    " cafe, coffee, trà, sữa, nước, sinh tố, bia, nhậu, chợ, siêu thị, rau, thịt, cá, trái cây,"
    " hoa quả, trứng, gạo, pizza, nhà hàng",
    "transport": "xăng, grab, taxi, xe, tàu, vé máy bay, thay nhớt, cầu đường",
    "home": "nhà, phòng, tiền điện, điện nước, tiền nước, internet, wifi, tiền mạng, gas, tiền rác",
    "shopping": "mua, áo, quần, giày, dép, túi, mũ, váy, mỹ phẩm, son, shopee, lazada, tiki,"
    " điện thoại, tai nghe, quà, nước hoa",
    "health": "thuốc, khám, bệnh viện, nha khoa, răng, viện phí, vitamin, gym, bảo hiểm y tế,"
    " phòng khám, nhà thuốc",
    "entertainment": "phim, game, netflix, spotify, karaoke, bida, du lịch, nhạc",
    "study": "sách, vở, bút, học, học phí, khóa học, tiếng anh",
}

_AMOUNT = re.compile(
    r"(?<![\w.,/])(?P<number>\d[\d.,]*)"
    r"(?:\s?(?P<unit>k|nghìn|ngàn|nghin|ngan|triệu|trieu|tr)(?P<rest>\d{1,3})?"
    r"(?P<half>\s(?:rưỡi|ruoi))?)?"
    r"\s?(?P<currency>đồng|đ|₫|vnd|usd|us\$|\$|eur|€|jpy|¥)?(?![\w/])",
    re.IGNORECASE,
)
_WEEKDAYS = {"2": 0, "hai": 0, "3": 1, "ba": 1, "4": 2, "tu": 2, "5": 3, "nam": 3}
_WEEKDAYS |= {"6": 4, "sau": 4, "7": 5, "bay": 5}
_DAY = re.compile(
    r"(?<![\w/])(?:hom (?P<relative>nay|qua|kia)|(?P<sunday>chu nhat)"
    r"|thu (?P<weekday>[2-7]|hai|ba|tu|nam|sau|bay)"
    r"|(?:ngay )?(?P<day>\d{1,2})/(?P<month>\d{1,2})(?:/(?P<year>\d{4}))?"
    r"|ngay (?P<day_only>\d{1,2}))(?![\w/])"
)


class QuickEntryError(ExpenseError):
    """Dòng gõ chưa đủ rõ để ghi."""


@dataclass(frozen=True)
class QuickEntry:
    amount: Money
    note: str
    spent_on: date | None  # None: dòng gõ không nói ngày


@dataclass(frozen=True)
class FrequentExpense:
    note: str
    amount: Money
    icon: str

    @property
    def line(self) -> str:
        """Dòng gõ tương đương; có đơn vị tiền để số trong ghi chú không bị hiểu là số tiền."""
        unit = "đ" if self.amount.currency == "VND" else f" {self.amount.currency.lower()}"
        return f"{self.note} {format_amount(self.amount)}{unit}"


# ---------- Tách dòng gõ ----------


def parse_quick_entry(line: str, currency: str, today: date) -> QuickEntry:
    """Tách số tiền và ngày ra khỏi dòng gõ, phần còn lại là ghi chú."""
    # Mỗi chữ cái có dấu là một ký tự, để vị trí trong bản không dấu cũng là vị trí trong dòng gõ
    line = " ".join(unicodedata.normalize("NFC", line).split())
    if not line:
        raise QuickEntryError("Bạn chưa gõ gì. Ví dụ: bún bò 45k")
    line, spent_on = _take_day(line, today)
    amount, start, end = _find_amount(line, currency)
    note = " ".join(f"{line[:start]} {line[end:]}".split()).strip(" ,;:.-")
    return QuickEntry(amount, note[:1].upper() + note[1:], spent_on)


def _take_day(line: str, today: date) -> tuple[str, date | None]:
    """Bỏ phần nói ngày khỏi dòng gõ. Ngày không ghi năm luôn là lần gần nhất đã qua."""
    plain = "".join(
        letter if len(letter) == 1 else original
        for original in line
        for letter in [without_accents(original)]
    )
    for match in _DAY.finditer(plain):
        day = _read_day(match, today)
        if day is not None:
            return f"{line[: match.start()]} {line[match.end() :]}", day
    return line, None


def _read_day(match: re.Match[str], today: date) -> date | None:
    """None khi không có ngày như vậy, ví dụ 31/02."""
    if match["relative"]:
        return today - timedelta(days=("nay", "qua", "kia").index(match["relative"]))
    if match["sunday"] or match["weekday"]:
        weekday = 6 if match["sunday"] else _WEEKDAYS[match["weekday"]]
        return today - timedelta(days=(today.weekday() - weekday) % 7)
    try:
        if match["day_only"]:
            is_past = int(match["day_only"]) <= today.day
            month_of_day = today if is_past else today.replace(day=1) - timedelta(days=1)
            return month_of_day.replace(day=int(match["day_only"]))
        day_number, month = int(match["day"]), int(match["month"])
        if match["year"]:
            return date(int(match["year"]), month, day_number)
        day = date(today.year, month, day_number)
        return day if day <= today else day.replace(year=today.year - 1)
    except ValueError:
        return None


def _find_amount(line: str, currency: str) -> tuple[Money, int, int]:
    """Số tiền và chỗ của nó trong dòng gõ.

    Số có đơn vị (`45k`, `1tr2`, `45.000đ`) thắng số trơn, để "2 ly cà phê 58k" là 58.000. Với tiền
    đồng, số trơn dưới 1.000 không được coi là tiền vì thường là số lượng.
    """
    with_unit, plain = [], []
    for match in _AMOUNT.finditer(line):
        amount = _read_amount(match, currency)
        if amount is None:
            continue
        if match["unit"] or match["currency"]:
            with_unit.append((amount, match.start(), match.end()))
        elif currency != "VND" or amount.amount_minor >= 1_000:
            plain.append((amount, match.start(), match.end()))
    found = with_unit or plain
    if not found:
        raise QuickEntryError(
            "Chưa thấy số tiền. Viết như 45k, 45.000 hoặc 1tr2"
            if currency == "VND"
            else "Chưa thấy số tiền. Viết như 12,50"
        )
    if len(found) > 1:
        raise QuickEntryError("Dòng này có hai số tiền. Hãy ghi từng khoản một")
    return found[0]


def _read_amount(match: re.Match[str], currency: str) -> Money | None:
    number = match["number"].rstrip(".,")
    try:
        if not match["unit"]:
            return Money.parse(number, currency)
        is_million = match["unit"].lower().startswith("tr")
        thousands = Money.parse("1k", currency).amount_minor
        unit = thousands * 1_000 if is_million else thousands
        if re.fullmatch(r"\d{1,3}([.,]\d{3})+", number) and not is_million:
            number = re.sub(r"[.,]", "", number)  # 1.250k là một triệu hai trăm năm mươi nghìn
        parts = re.fullmatch(r"(\d+)(?:[.,](\d{1,3}))?", number)
        if parts is None:
            return None
        # 1tr2 là 1,2 triệu; 4k5 là 4,5 nghìn
        fraction = parts[2] or match["rest"] or ("5" if match["half"] else "")
        amount = int(parts[1]) * unit + int(fraction.ljust(3, "0")) * unit // 1_000
        return Money(amount, currency) if amount else None
    except MoneyError:
        return None


# ---------- Đoán danh mục ----------


def _words(text: str) -> str:
    """Các từ viết thường cách nhau một dấu cách, có khoảng trắng hai đầu để so nguyên từ."""
    return f" {' '.join(re.findall(r'\w+', unicodedata.normalize('NFC', text).lower()))} "


def guess_category(session: Session, user_id: int, note: str) -> ExpenseCategory:
    """Danh mục của khoản cùng tên ghi gần nhất, rồi tới tên danh mục và từ quen thuộc có trong ghi
    chú; không đoán được thì là "Khác". Nhờ vậy người dùng sửa một lần là lần sau app nhớ."""
    categories = list_categories(session, user_id)
    fallback = next(category for category in categories if category.is_fallback)
    words = _words(note)
    if not words.strip():
        return fallback
    by_id = {category.id: category for category in categories}
    past_notes = session.exec(
        select(Expense.note, Expense.category_id)
        .where(Expense.user_id == user_id, col(Expense.note).is_not(None))
        .order_by(col(Expense.created_at).desc(), col(Expense.id).desc())
        .limit(1000)
    ).all()
    for past_note, category_id in past_notes:
        if category_id in by_id and without_accents(_words(past_note or "")) == without_accents(
            words
        ):
            return by_id[category_id]

    phrases = [(_words(category.name), category) for category in categories]
    phrases += [
        (_words(phrase), category)
        for category in categories
        if category.is_builtin and category.icon in FAMILIAR_WORDS
        for phrase in FAMILIAR_WORDS[category.icon].split(",")
    ]
    # Gõ không dấu thì so không dấu; gõ có dấu thì phải đúng dấu, vì "sách" khác "sạch"
    is_plain = without_accents(words) == words
    matches = [
        (len(phrase), category)
        for phrase, category in phrases
        if (without_accents(phrase) if is_plain else phrase) in words
    ]
    return max(matches, key=lambda match: match[0], default=(0, fallback))[1]


def draft_from_line(
    session: Session,
    user: User,
    line: str,
    category_id: int | None = None,
    spent_on: date | None = None,
    now: datetime | None = None,
) -> ExpenseDraft:
    """Khoản chi sẽ được ghi từ dòng gõ. Danh mục và ngày người dùng tự chọn thắng phần app đoán."""
    today = logical_today_for(user, now)
    entry = parse_quick_entry(line, user.default_currency, today)
    return ExpenseDraft(
        category_id=category_id or guess_category(session, user.id, entry.note).id,
        amount=entry.amount,
        note=entry.note,
        spent_on=spent_on or entry.spent_on or today,
    )


# ---------- Khoản hay ghi ----------


def frequent_expenses(
    session: Session, user: User, today: date, limit: int = 5
) -> list[FrequentExpense]:
    """Những ghi chú xuất hiện từ hai lần trong 60 ngày qua, nhiều lần nhất trước, kèm số tiền của
    lần gần nhất."""
    query = (
        select(Expense, ExpenseCategory)
        .join(ExpenseCategory, col(Expense.category_id) == col(ExpenseCategory.id))
        .where(
            Expense.user_id == user.id,
            Expense.currency == user.default_currency,
            Expense.spent_on >= today - timedelta(days=60),
            col(Expense.note).is_not(None),
            col(ExpenseCategory.is_archived).is_(False),
        )
        .order_by(col(Expense.spent_on).desc(), col(Expense.id).desc())
    )
    groups: dict[str, list[FrequentExpense]] = {}
    for expense, category in session.exec(query):
        if expense.note and len(expense.note) <= 40:
            groups.setdefault(_words(expense.note), []).append(
                FrequentExpense(expense.note, expense_money(expense), category.icon)
            )
    repeated = [group for group in groups.values() if len(group) > 1]
    repeated.sort(key=len, reverse=True)
    return [group[0] for group in repeated[:limit]]
