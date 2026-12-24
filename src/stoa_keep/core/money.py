"""Kiểu `Money`: số tiền lưu bằng số nguyên theo đơn vị nhỏ nhất, luôn đi kèm loại tiền.

Theo ADR-0005. Không bao giờ dùng `float` cho tiền: `0.1 + 0.2` trong float là
`0.30000000000000004`, cộng dồn nhiều khoản sẽ lệch. Ở đây mọi phép tính là phép tính số nguyên.

- 50.000 đồng lưu `Money(50000, "VND")` vì VND không có phần lẻ.
- 12,34 đô la lưu `Money(1234, "USD")` vì USD có 2 chữ số thập phân (đơn vị nhỏ nhất là cent).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import total_ordering

# Số chữ số thập phân theo ISO 4217. Thêm loại tiền mới: thêm vào cả hai bảng.
CURRENCY_DECIMALS: dict[str, int] = {"VND": 0, "USD": 2, "EUR": 2, "JPY": 0}
CURRENCY_SYMBOLS: dict[str, str] = {"VND": "₫", "USD": "US$", "EUR": "€", "JPY": "¥"}

# Dấu phân cách khi hiển thị kiểu Việt Nam: 1.234.567,89
THOUSANDS_SEPARATOR = "."
DECIMAL_SEPARATOR = ","


class MoneyError(ValueError):
    """Lỗi chung về tiền. Kế thừa ValueError để Pydantic biến thành lỗi kiểm tra dữ liệu."""


class UnsupportedCurrencyError(MoneyError):
    pass


class CurrencyMismatchError(MoneyError):
    pass


class InvalidAmountError(MoneyError):
    pass


def currency_decimals(currency: str) -> int:
    """Số chữ số thập phân của loại tiền, báo lỗi nếu loại tiền chưa hỗ trợ."""
    try:
        return CURRENCY_DECIMALS[currency]
    except KeyError:
        raise UnsupportedCurrencyError(f"Loại tiền chưa hỗ trợ: {currency!r}") from None


@total_ordering
@dataclass(frozen=True, slots=True)
class Money:
    """Value object: hai `Money` bằng nhau khi cùng số tiền và cùng loại tiền.

    `frozen=True` khiến đối tượng bất biến: không ai sửa được số tiền sau khi tạo, nên truyền đi
    khắp nơi mà không sợ bị đổi ngầm.
    """

    amount_minor: int
    currency: str

    def __post_init__(self) -> None:
        # bool là lớp con của int trong Python, phải chặn riêng để Money(True, ...) không lọt qua
        if not isinstance(self.amount_minor, int) or isinstance(self.amount_minor, bool):
            raise InvalidAmountError("amount_minor phải là số nguyên (int), không dùng float")
        currency_decimals(self.currency)

    @classmethod
    def zero(cls, currency: str) -> Money:
        return cls(0, currency)

    @classmethod
    def parse(cls, text: str, currency: str) -> Money:
        """Đổi chữ người dùng gõ sang `Money`. Xem `parse_amount_minor` để biết các dạng hỗ trợ."""
        return cls(parse_amount_minor(text, currency), currency)

    def _check_same_currency(self, other: Money) -> None:
        if other.currency != self.currency:
            raise CurrencyMismatchError(
                f"Không cộng hay so sánh được {self.currency} với {other.currency}"
            )

    def __add__(self, other: object) -> Money:
        if not isinstance(other, Money):
            return NotImplemented
        self._check_same_currency(other)
        return Money(self.amount_minor + other.amount_minor, self.currency)

    def __sub__(self, other: object) -> Money:
        if not isinstance(other, Money):
            return NotImplemented
        self._check_same_currency(other)
        return Money(self.amount_minor - other.amount_minor, self.currency)

    def __neg__(self) -> Money:
        return Money(-self.amount_minor, self.currency)

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        self._check_same_currency(other)
        return self.amount_minor < other.amount_minor

    def __str__(self) -> str:
        return format_money(self)


def sum_money(items: Iterable[Money], currency: str) -> Money:
    """Cộng một danh sách `Money` cùng loại tiền; danh sách rỗng trả về 0 của `currency`."""
    total = Money.zero(currency)
    for item in items:
        total = total + item
    return total


def format_amount(money: Money) -> str:
    """Chỉ phần số, kiểu Việt Nam: `50.000`, `1.234,50`. `parse_amount_minor` đọc lại được."""
    decimals = currency_decimals(money.currency)
    sign = "-" if money.amount_minor < 0 else ""
    whole, fraction = divmod(abs(money.amount_minor), 10**decimals)
    whole_text = f"{whole:,}".replace(",", THOUSANDS_SEPARATOR)
    fraction_text = f"{DECIMAL_SEPARATOR}{fraction:0{decimals}d}" if decimals else ""
    return f"{sign}{whole_text}{fraction_text}"


def format_money(money: Money) -> str:
    """Hiển thị kiểu Việt Nam kèm ký hiệu: `50.000 ₫`, `1.234,50 US$`, `-12,00 €`."""
    return f"{format_amount(money)} {CURRENCY_SYMBOLS[money.currency]}"


def format_plain_amount(money: Money) -> str:
    """Số trơn cho máy đọc, không dấu hàng nghìn, dấu thập phân là dấu chấm: `50000`, `1234.50`."""
    return format_amount(money).replace(THOUSANDS_SEPARATOR, "").replace(DECIMAL_SEPARATOR, ".")


def format_short_money(money: Money) -> str:
    """Số tiền đồng rút gọn cho chỗ hẹp như nhãn biểu đồ: `607k`, `2,15 tr`, `1,2 tỷ`. Loại tiền
    khác giữ nguyên. Chỉ dùng khi số đầy đủ cũng có trên trang."""
    if money.currency != "VND" or money.amount_minor < 1_000:
        return format_money(money)
    # Làm tròn bằng số nguyên; 999.950 đồng thành "1 tr" chứ không phải "1000k"
    thousands = (money.amount_minor + 500) // 1_000
    if thousands < 1_000:
        return f"{thousands}k"
    unit, hundredths = "tr", (money.amount_minor + 5_000) // 10_000
    if hundredths >= 100_000:
        unit, hundredths = "tỷ", (money.amount_minor + 5_000_000) // 10_000_000
    whole, fraction = divmod(hundredths, 100)
    fraction_text = f"{fraction:02d}".rstrip("0")
    whole_text = f"{whole:,}".replace(",", THOUSANDS_SEPARATOR)
    separator = DECIMAL_SEPARATOR if fraction_text else ""
    return f"{whole_text}{separator}{fraction_text} {unit}"


_AMOUNT_PATTERN = re.compile(r"^(?P<number>[0-9][0-9.,]*)(?P<thousands_suffix>k?)$")


def parse_amount_minor(text: str, currency: str) -> int:
    """Đổi chữ người dùng gõ sang số nguyên theo đơn vị nhỏ nhất. Không dùng float ở bước nào.

    Quy tắc, để gõ nhanh trên điện thoại:
    - Bỏ khoảng trắng và ký hiệu tiền: `50 000`, `50.000đ`, `50,000 ₫` đều là 50.000 đồng.
    - Hậu tố `k` nghĩa là nghìn: `50k` là 50.000, `1,5k` là 1.500.
    - Loại tiền không có phần lẻ (VND): `.` và `,` đều là dấu phân cách hàng nghìn.
    - Loại tiền có phần lẻ (USD): nếu có cả `.` và `,` thì dấu đứng sau cùng là dấu thập phân
      (`1.234,5` hoặc `1,234.5`). Nếu chỉ có một loại dấu, xuất hiện một lần và theo sau không quá
      số chữ số thập phân cho phép thì đó là dấu thập phân (`12,34`, `12.5`); còn lại là hàng nghìn.
    - Sau dấu phân cách hàng nghìn phải đúng 3 chữ số; phần lẻ không được dài hơn mức cho phép.
    - Số tiền phải lớn hơn 0.
    """
    decimals = currency_decimals(currency)
    cleaned = re.sub(r"\s", "", text).lower()
    cleaned = re.sub(r"(đ|₫|vnd|usd|us\$|\$|€|eur|¥|jpy)$", "", cleaned)
    match = _AMOUNT_PATTERN.match(cleaned)
    if not match:
        raise InvalidAmountError(f"Số tiền không hợp lệ: {text!r}")
    number = match["number"]
    multiplier_exponent = 3 if match["thousands_suffix"] else 0

    whole_part, fraction_part = _split_whole_and_fraction(number, decimals + multiplier_exponent)
    groups = re.split(r"[.,]", whole_part)
    if any(len(group) != 3 for group in groups[1:]) or groups[0] == "":
        raise InvalidAmountError(f"Số tiền không hợp lệ: {text!r}")
    allowed_fraction_digits = decimals + multiplier_exponent
    if len(fraction_part) > allowed_fraction_digits:
        raise InvalidAmountError(f"{currency} chỉ cho phép {decimals} chữ số thập phân: {text!r}")

    # Ghép phần nguyên và phần lẻ thành một số nguyên, rồi thêm số 0 cho các chữ số lẻ còn thiếu.
    digits = "".join(groups) + fraction_part
    amount_minor = int(digits + "0" * (allowed_fraction_digits - len(fraction_part)))
    if amount_minor <= 0:
        raise InvalidAmountError("Số tiền phải lớn hơn 0")
    return amount_minor


def _split_whole_and_fraction(number: str, max_fraction_digits: int) -> tuple[str, str]:
    """Tách `number` thành phần nguyên (còn dấu hàng nghìn) và phần lẻ (chỉ chữ số)."""
    if max_fraction_digits == 0:
        return number, ""
    last_separator_index = max(number.rfind("."), number.rfind(","))
    if last_separator_index == -1:
        return number, ""
    separator = number[last_separator_index]
    tail = number[last_separator_index + 1 :]
    has_both_separators = "." in number and "," in number
    is_single_separator = number.count(separator) == 1
    if has_both_separators or (is_single_separator and len(tail) <= max_fraction_digits):
        if has_both_separators and number.count(separator) > 1:
            raise InvalidAmountError(f"Số tiền không hợp lệ: {number!r}")
        return number[:last_separator_index], tail
    return number, ""
