"""Câu trích dẫn cuối trang chủ chọn theo buổi và đổi thứ tự theo ngày."""

from datetime import UTC, date, datetime, timedelta

import pytest

from stoa_keep.web.quotes import closing_quotes_for


@pytest.mark.parametrize(
    ("hour", "title"),
    [
        (3, "Cho buổi tối"),
        (4, "Cho buổi sáng"),
        (10, "Cho buổi sáng"),
        (11, "Cho giữa ngày"),
        (17, "Cho giữa ngày"),
        (18, "Cho buổi tối"),
    ],
)
def test_quotes_follow_the_time_of_day(hour, title):
    assert (
        closing_quotes_for(datetime(2026, 12, 24, hour, tzinfo=UTC), date(2026, 12, 24)).title
        == title
    )


def test_first_quote_stays_and_the_others_change_order_every_day():
    now = datetime(2026, 12, 24, 20, tzinfo=UTC)
    today = date(2026, 12, 24)
    tonight = closing_quotes_for(now, today).quotes
    tomorrow = closing_quotes_for(now, today + timedelta(days=1)).quotes
    assert tonight[0] == tomorrow[0]
    assert tonight[1] != tomorrow[1]
    assert set(tonight) == set(tomorrow)
