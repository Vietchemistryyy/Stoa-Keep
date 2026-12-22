from datetime import UTC, date, datetime

import pytest

from stoa_keep.core.vietnamese_dates import (
    format_date,
    format_time_and_date,
    format_weekday,
    parse_date,
)


def test_dates_are_written_day_first_with_24_hour_clock():
    assert format_date(date(2026, 3, 2)) == "02/03/2026"
    assert format_time_and_date(datetime(2026, 12, 22, 15, 5, tzinfo=UTC)) == "15:05, 22/12/2026"


def test_weekday_names():
    assert format_weekday(date(2026, 12, 22)) == "Thứ Ba"
    assert format_weekday(date(2026, 12, 27)) == "Chủ Nhật"


@pytest.mark.parametrize("text", ["02/03/2026", "2/3/2026", " 2-3-2026 ", "2.3.2026"])
def test_parse_date_reads_day_first(text):
    assert parse_date(text) == date(2026, 3, 2)


@pytest.mark.parametrize("text", ["12/22/2026", "31/02/2026", "2026-12-22", "22/12", "hôm nay"])
def test_parse_date_rejects_wrong_dates(text):
    with pytest.raises(ValueError):
        parse_date(text)
