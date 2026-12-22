from datetime import date, timedelta

import pytest

from stoa_keep.core.lunar_calendar import lunar_to_solar


@pytest.mark.parametrize(
    "new_year",
    [
        date(2024, 2, 10),
        date(2025, 1, 29),
        date(2026, 2, 17),
        date(2027, 2, 6),
        date(2029, 2, 13),
        # Lệch múi giờ nên Việt Nam ăn Tết trước Trung Quốc một ngày, năm 1985 sớm cả tháng
        date(1968, 1, 29),
        date(1985, 1, 21),
        date(2007, 2, 17),
        date(2030, 2, 2),
    ],
)
def test_lunar_new_year_matches_published_vietnamese_dates(new_year):
    assert lunar_to_solar(new_year.year, 1, 1) == new_year


@pytest.mark.parametrize(
    ("month", "day", "published"),
    [
        (3, 10, date(2024, 4, 18)),
        (3, 10, date(2025, 4, 7)),
        (3, 10, date(2026, 4, 26)),
        (3, 10, date(2027, 4, 16)),
        (7, 15, date(2026, 8, 27)),
        (7, 15, date(2027, 8, 16)),
        (8, 15, date(2025, 10, 6)),
        (8, 15, date(2026, 9, 25)),
        (8, 15, date(2027, 9, 15)),
        (8, 15, date(2028, 10, 3)),
    ],
)
def test_lunar_holidays_match_published_vietnamese_dates(month, day, published):
    assert lunar_to_solar(published.year, month, day) == published


@pytest.mark.parametrize("year", range(2025, 2034))
def test_last_lunar_month_has_no_thirtieth_day_until_2033(year):
    """Báo chí đã đưa tin: từ 2025 tới 2032 không có 30 Tết, đến 2033 mới có lại."""
    first_day_of_last_month = lunar_to_solar(year - 1, 12, 1)
    length = lunar_to_solar(year, 1, 1) - first_day_of_last_month
    assert length == timedelta(days=30 if year == 2033 else 29)
