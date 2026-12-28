import pytest

from stoa_keep.core.money import (
    CurrencyMismatchError,
    InvalidAmountError,
    Money,
    UnsupportedCurrencyError,
    format_amount,
    format_money,
    format_short_money,
    parse_amount_minor,
    sum_money,
)


def test_float_is_wrong_but_money_is_exact():
    assert 0.1 + 0.2 != 0.3
    assert Money(10, "USD") + Money(20, "USD") == Money(30, "USD")


def test_money_rejects_float_and_bool_amounts():
    with pytest.raises(InvalidAmountError):
        Money(12.5, "USD")
    with pytest.raises(InvalidAmountError):
        Money(True, "VND")


def test_money_rejects_unknown_currency():
    with pytest.raises(UnsupportedCurrencyError):
        Money(100, "ABC")


def test_money_is_immutable():
    money = Money(100, "VND")
    with pytest.raises(AttributeError):
        money.amount_minor = 200


def test_add_subtract_and_compare_same_currency():
    lunch = Money(50_000, "VND")
    coffee = Money(30_000, "VND")
    assert lunch + coffee == Money(80_000, "VND")
    assert lunch - coffee == Money(20_000, "VND")
    assert -coffee == Money(-30_000, "VND")
    assert coffee < lunch
    assert max(lunch, coffee) == lunch


def test_mixing_currencies_raises():
    with pytest.raises(CurrencyMismatchError):
        Money(100, "VND") + Money(100, "USD")
    with pytest.raises(CurrencyMismatchError):
        _ = Money(100, "VND") < Money(100, "USD")


def test_money_with_same_amount_but_different_currency_is_not_equal():
    assert Money(100, "VND") != Money(100, "JPY")


def test_sum_money():
    items = [Money(50_000, "VND"), Money(25_000, "VND"), Money(5_000, "VND")]
    assert sum_money(items, "VND") == Money(80_000, "VND")
    assert sum_money([], "VND") == Money(0, "VND")


@pytest.mark.parametrize(
    ("money", "expected"),
    [
        (Money(50_000, "VND"), "50.000 ₫"),
        (Money(1_234_567, "VND"), "1.234.567 ₫"),
        (Money(0, "VND"), "0 ₫"),
        (Money(1234, "USD"), "12,34 US$"),
        (Money(123_450, "USD"), "1.234,50 US$"),
        (Money(5, "EUR"), "0,05 €"),
        (Money(-1200, "EUR"), "-12,00 €"),
        (Money(500, "JPY"), "500 ¥"),
    ],
)
def test_format_money(money, expected):
    assert format_money(money) == expected
    assert str(money) == expected


@pytest.mark.parametrize(
    ("text", "currency", "expected"),
    [
        ("50000", "VND", 50_000),
        ("50.000", "VND", 50_000),
        ("50,000", "VND", 50_000),
        ("50 000", "VND", 50_000),
        ("1.234.567", "VND", 1_234_567),
        ("50.000đ", "VND", 50_000),
        ("50.000 ₫", "VND", 50_000),
        ("50k", "VND", 50_000),
        ("1,5k", "VND", 1_500),
        # Dấu hàng nghìn đứng trước k (#263)
        ("4.500k", "VND", 4_500_000),
        ("4,500k", "VND", 4_500_000),
        ("1.234.567k", "VND", 1_234_567_000),
        ("4.500,5k", "VND", 4_500_500),
        ("4,5k", "VND", 4_500),
        ("4,50k", "VND", 4_500),
        ("0,500k", "VND", 500),
        ("4500k", "VND", 4_500_000),
        ("4.500K", "VND", 4_500_000),
        ("50 nghìn", "VND", 50_000),
        ("50 ngàn đồng", "VND", 50_000),
        ("4k5", "VND", 4_500),
        ("4 nghìn rưỡi", "VND", 4_500),
        ("1tr", "VND", 1_000_000),
        ("1tr2", "VND", 1_200_000),
        ("1tr05", "VND", 1_050_000),
        ("1TR250", "VND", 1_250_000),
        ("1,5tr", "VND", 1_500_000),
        ("1.250 triệu", "VND", 1_250_000),
        ("2 trieu ruoi", "VND", 2_500_000),
        ("2 triệu rưỡi", "VND", 2_500_000),
        ("2 trie\u0323\u0302u", "VND", 2_000_000),  # dấu gõ rời, như bàn phím của macOS
        ("1tr200k", "VND", 1_200_000),
        ("1 triệu 200 nghìn", "VND", 1_200_000),
        ("1 tỷ", "VND", 1_000_000_000),
        ("1,2 tỉ", "VND", 1_200_000_000),
        ("1 tỷ 200 triệu 50k", "VND", 1_200_050_000),
        ("1 tỷ rưỡi", "VND", 1_500_000_000),
        ("50.000 VNĐ", "VND", 50_000),
        ("₫50.000", "VND", 50_000),
        ("1.5k", "USD", 150_000),
        ("4.500k", "USD", 450_000_000),
        ("$12.50", "USD", 1250),
        ("12", "USD", 1200),
        ("12,34", "USD", 1234),
        ("12.34", "USD", 1234),
        ("12,5", "USD", 1250),
        ("1,234", "USD", 123_400),
        ("1.234,56", "USD", 123_456),
        ("1,234.56", "USD", 123_456),
        ("1.234.567,89", "USD", 123_456_789),
        ("12.34$", "USD", 1234),
    ],
)
def test_parse_amount_minor(text, currency, expected):
    assert parse_amount_minor(text, currency) == expected


@pytest.mark.parametrize(
    ("text", "currency"),
    [
        ("", "VND"),
        ("abc", "VND"),
        ("0", "VND"),
        ("-50000", "VND"),
        ("50.00", "VND"),
        ("5.0000", "VND"),
        ("1,2,3", "VND"),
        ("12,345.6.7", "USD"),
        ("1,234,5", "USD"),
        ("0,00", "USD"),
        ("1e5", "VND"),
        ("5$", "VND"),
        ("$5", "VND"),
        ("50.000đ", "USD"),
        ("1,5tr2", "VND"),
        ("1,5tr rưỡi", "VND"),
        ("200k1tr", "VND"),
        ("45k20k", "VND"),
        ("1,2345k", "VND"),
        ("1.2.3tr", "VND"),
        ("k", "VND"),
        ("2.000.000 tỷ", "VND"),
        ("9" * 5000, "VND"),
    ],
)
def test_parse_amount_minor_rejects_invalid_text(text, currency):
    with pytest.raises(InvalidAmountError):
        parse_amount_minor(text, currency)


def test_money_parse_returns_money():
    assert Money.parse("50.000", "VND") == Money(50_000, "VND")


@pytest.mark.parametrize(
    "money", [Money(50_000, "VND"), Money(1_234_567, "VND"), Money(123_450, "USD"), Money(5, "EUR")]
)
def test_format_amount_round_trips_through_parse(money):
    assert Money.parse(format_amount(money), money.currency) == money


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (0, "0 ₫"),
        (999, "999 ₫"),
        (607_000, "607k"),
        (999_499, "999k"),
        (999_500, "1 tr"),
        (2_150_000, "2,15 tr"),
        (12_500_000, "12,5 tr"),
        (999_996_000, "1 tỷ"),
        (1_250_000_000_000, "1.250 tỷ"),
    ],
)
def test_short_money_keeps_at_most_two_decimals(amount, expected):
    assert format_short_money(Money(amount, "VND")) == expected


def test_short_money_leaves_other_currencies_unchanged():
    assert format_short_money(Money(123_450, "USD")) == format_money(Money(123_450, "USD"))
