from datetime import UTC, date, datetime, time

import pytest

from stoa_keep.core.vietnamese_dates import (
    format_date,
    format_time_and_date,
    format_weekday,
    parse_date,
    parse_time,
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


@pytest.mark.parametrize("text", ["8:30", "08:30", "8h30", "8.30", "830", " 0830 "])
def test_parse_time_accepts_common_ways_of_writing(text):
    assert parse_time(text) == time(8, 30)


@pytest.mark.parametrize("text", ["14", "14h", "14H", "14:00", "1400"])
def test_parse_time_without_minutes_is_on_the_hour(text):
    assert parse_time(text) == time(14)


@pytest.mark.parametrize("text", ["", "24:00", "8:60", "8:3", "sáng", "8:30 PM"])
def test_parse_time_rejects_wrong_times(text):
    with pytest.raises(ValueError):
        parse_time(text)
