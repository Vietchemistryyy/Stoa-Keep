from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from stoa_keep.core.clock import logical_date, logical_day_bounds, logical_today, to_local, utc_now

VIETNAM = "Asia/Ho_Chi_Minh"


def vietnam_time(day: int, hour: int, minute: int = 0) -> datetime:
    """Một thời điểm trong tháng 12/2026 theo giờ Việt Nam (UTC+7), đổi về UTC như server thấy."""
    local = datetime(2026, 12, day, hour, minute, tzinfo=timezone(timedelta(hours=7)))
    return local.astimezone(UTC)


def test_utc_now_has_timezone():
    assert utc_now().tzinfo is UTC


def test_server_date_and_vietnam_date_differ_late_at_night_utc():
    # 23:30 UTC ngày 15 là 6:30 sáng ngày 16 ở Việt Nam
    moment = datetime(2026, 12, 15, 23, 30, tzinfo=UTC)
    assert moment.date() == date(2026, 12, 15)
    assert logical_date(moment, VIETNAM, day_start_hour=4) == date(2026, 12, 16)


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (vietnam_time(16, 22, 0), date(2026, 12, 16)),  # tối bình thường
        (vietnam_time(17, 0, 30), date(2026, 12, 16)),  # sau nửa đêm, vẫn là "tối nay"
        (vietnam_time(17, 3, 59), date(2026, 12, 16)),
        (vietnam_time(17, 4, 0), date(2026, 12, 17)),  # đúng giờ cắt: sang ngày mới
        (vietnam_time(17, 12, 0), date(2026, 12, 17)),
    ],
)
def test_logical_date_with_day_start_at_four(moment, expected):
    assert logical_date(moment, VIETNAM, day_start_hour=4) == expected


def test_day_start_hour_zero_means_calendar_day():
    assert logical_date(vietnam_time(17, 0, 30), VIETNAM, day_start_hour=0) == date(2026, 12, 17)


def test_logical_date_across_month_and_year_boundary():
    moment = datetime(2027, 1, 1, 1, 0, tzinfo=timezone(timedelta(hours=7)))
    assert logical_date(moment, VIETNAM, day_start_hour=4) == date(2026, 12, 31)


def test_logical_date_uses_timezone_name_with_daylight_saving():
    # New York: 3:30 sáng vẫn là ngày hôm trước, cả mùa hè (UTC-4) lẫn mùa đông (UTC-5)
    summer = datetime(2026, 7, 2, 7, 30, tzinfo=UTC)  # 3:30 EDT
    winter = datetime(2026, 12, 2, 8, 30, tzinfo=UTC)  # 3:30 EST
    assert logical_date(summer, "America/New_York", 4) == date(2026, 7, 1)
    assert logical_date(winter, "America/New_York", 4) == date(2026, 12, 1)


def test_naive_datetime_is_rejected():
    naive = datetime(2026, 12, 17, 0, 30)  # noqa: DTZ001 (cố ý tạo thời điểm thiếu múi giờ)
    with pytest.raises(ValueError, match="múi giờ"):
        to_local(naive, VIETNAM)


def test_invalid_day_start_hour_is_rejected():
    with pytest.raises(ValueError):
        logical_date(vietnam_time(17, 0), VIETNAM, day_start_hour=24)


def test_logical_today_reads_defaults_from_settings(monkeypatch):
    from stoa_keep.core.config import get_settings

    monkeypatch.setenv("STOA_TIMEZONE", VIETNAM)
    monkeypatch.setenv("STOA_DAY_START_HOUR", "4")
    get_settings.cache_clear()
    assert logical_today(now=vietnam_time(17, 0, 30)) == date(2026, 12, 16)
    assert logical_today(day_start_hour=0, now=vietnam_time(17, 0, 30)) == date(2026, 12, 17)


def test_logical_day_bounds_match_logical_date():
    start, end = logical_day_bounds(date(2026, 12, 16), "Asia/Ho_Chi_Minh", 4)
    assert start == datetime(2026, 12, 15, 21, tzinfo=UTC)
    assert end == datetime(2026, 12, 16, 21, tzinfo=UTC)
    last_moment = end - timedelta(microseconds=1)
    assert logical_date(last_moment, "Asia/Ho_Chi_Minh", 4) == date(2026, 12, 16)
    assert logical_date(end, "Asia/Ho_Chi_Minh", 4) == date(2026, 12, 17)
