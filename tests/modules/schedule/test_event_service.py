from datetime import UTC, date, datetime, time

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from stoa_keep.core.clock import as_utc
from stoa_keep.modules.schedule import event_service
from stoa_keep.modules.schedule.models import ScheduleEvent
from stoa_keep.modules.schedule.schemas import EventDraft

MONDAY = date(2026, 12, 21)


@pytest.fixture
def user(make_user):
    return make_user()


@pytest.fixture
def add_event(db_session, user):
    def _add_event(title, first_day, start=None, end=None, last_day=None):
        draft = EventDraft(
            title=title,
            first_day=first_day,
            last_day=last_day or first_day,
            start_time=start,
            end_time=end,
        )
        return event_service.create_event(db_session, user, draft)

    return _add_event


@pytest.fixture
def week(db_session, user):
    """Lịch của tuần bắt đầu 21/12/2026: ngày trong tháng -> các cặp (tên, giờ hiện ra)."""

    def _week():
        days = event_service.list_calendar_days(db_session, user, MONDAY, 7)
        return {
            item.day.day: [(event.title, event.time_label(item.day)) for event in item.occurrences]
            for item in days
            if item.occurrences
        }

    return _week


def test_day_lists_all_day_events_first_then_by_start_time(add_event, week):
    add_event("chiều", date(2026, 12, 22), time(14), time(15, 30))
    add_event("sáng", date(2026, 12, 22), time(8, 30), time(9))
    add_event("sinh nhật", date(2026, 12, 22))
    assert week() == {
        22: [("sinh nhật", "Cả ngày"), ("sáng", "08:30 - 09:00"), ("chiều", "14:00 - 15:30")]
    }


def test_event_across_midnight_shows_its_part_on_each_day(add_event, week):
    add_event("chuyến tàu", date(2026, 12, 22), time(22), time(6), date(2026, 12, 24))
    assert week() == {
        22: [("chuyến tàu", "Từ 22:00")],
        23: [("chuyến tàu", "Cả ngày")],
        24: [("chuyến tàu", "Đến 06:00")],
    }


def test_event_ending_at_midnight_stays_on_its_own_day(add_event, week):
    add_event("tiệc", date(2026, 12, 22), time(20), time(0), date(2026, 12, 23))
    assert week() == {22: [("tiệc", "20:00 - 00:00")]}


def test_week_includes_events_that_only_touch_its_edges(add_event, week):
    add_event("nghỉ dài", date(2026, 12, 1), last_day=MONDAY)
    add_event("đêm Chủ Nhật", date(2026, 12, 27), time(23), time(1), date(2026, 12, 28))
    add_event("tuần trước", date(2026, 12, 20), time(22), time(0), MONDAY)
    add_event("tuần sau", date(2026, 12, 28), time(0), time(1))
    assert week() == {21: [("nghỉ dài", "Cả ngày")], 27: [("đêm Chủ Nhật", "Từ 23:00")]}


def test_local_time_is_stored_in_utc(add_event):
    event = add_event("họp", date(2026, 12, 22), time(6), time(7))
    assert as_utc(event.starts_at) == datetime(2026, 12, 21, 23, tzinfo=UTC)
    assert (event.start_date, event.timezone) == (None, "Asia/Ho_Chi_Minh")


def test_event_during_the_hour_skipped_by_summer_time_keeps_its_length(db_session, make_user):
    # New York 14/3/2027: 2h sáng nhảy thẳng tới 3h, nên 2h45 tính ra sau 3h15
    user = make_user("newyork@example.com", timezone="America/New_York")
    day = date(2027, 3, 14)
    draft = EventDraft(
        title="ca đêm", first_day=day, last_day=day, start_time=time(2, 45), end_time=time(3, 15)
    )
    event = event_service.create_event(db_session, user, draft)
    assert (event.ends_at - event.starts_at).total_seconds() == 30 * 60


def test_update_can_turn_a_timed_event_into_an_all_day_one(db_session, user, add_event, week):
    event = add_event("họp", date(2026, 12, 22), time(9), time(10))
    draft = EventDraft(title="hội thảo", first_day=MONDAY, last_day=date(2026, 12, 22))
    event_service.update_event(db_session, user, event.id, draft)
    assert week() == {21: [("hội thảo", "Cả ngày")], 22: [("hội thảo", "Cả ngày")]}


@pytest.mark.parametrize(
    "fields",
    [
        {"title": "  "},
        {"last_day": date(2026, 12, 20)},
        {"start_time": time(9)},
        {"start_time": time(9), "end_time": time(9)},
        {"first_day": date(1999, 12, 31)},
    ],
)
def test_draft_refuses_impossible_events(fields):
    with pytest.raises(ValidationError):
        EventDraft(**{"title": "họp", "first_day": MONDAY, "last_day": MONDAY} | fields)


NOON = datetime(2026, 12, 22, 12, tzinfo=UTC)


@pytest.mark.parametrize(
    "columns",
    [
        {},
        {"starts_at": NOON},
        {"starts_at": NOON, "ends_at": NOON},
        {"start_date": MONDAY, "end_date": date(2026, 12, 20)},
        {"starts_at": NOON, "ends_at": NOON.replace(hour=13), "start_date": MONDAY},
    ],
)
def test_database_refuses_events_that_are_neither_timed_nor_all_day(db_session, user, columns):
    db_session.add(ScheduleEvent(user_id=user.id, title="họp", timezone="UTC", **columns))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
