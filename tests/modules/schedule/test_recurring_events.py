from datetime import UTC, date, datetime, time, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from stoa_keep.core.clock import as_utc
from stoa_keep.modules.schedule import event_service, recurrence
from stoa_keep.modules.schedule.models import ScheduleEventException
from stoa_keep.modules.schedule.schemas import EventDraft, Recurrence

MONDAY = date(2026, 12, 21)


@pytest.fixture
def user(make_user):
    return make_user()


def draft(first_day=MONDAY, start=9, title="họp", length=0, **repeat):
    """Sự kiện một tiếng từ `start` giờ, hoặc cả ngày khi `start` là None."""
    return EventDraft(
        title=title,
        first_day=first_day,
        last_day=first_day + timedelta(days=length),
        start_time=None if start is None else time(start),
        end_time=None if start is None else time(start + 1),
        recurrence=Recurrence(**repeat) if repeat else None,
    )


@pytest.fixture
def days_of(db_session, user):
    """Các ngày có sự kiện trong khoảng, kèm giờ hiện ra."""

    def _days_of(first_day, day_count=7):
        days = event_service.list_calendar_days(db_session, user, first_day, day_count)
        return [
            (item.day, occurrence.time_label(item.day))
            for item in days
            for occurrence in item.occurrences
        ]

    return _days_of


def dates(shown):
    return [day for day, _ in shown]


def test_daily_event_repeats_until_its_last_day(db_session, user, days_of):
    until = date(2026, 12, 23)
    event = event_service.create_event(db_session, user, draft(frequency="daily", until=until))
    assert dates(days_of(MONDAY)) == [MONDAY, date(2026, 12, 22), until]
    assert event.recurrence_ends_on == until


def test_weekly_event_starts_on_the_first_chosen_weekday(db_session, user, days_of):
    tuesday = date(2026, 12, 22)
    event = event_service.create_event(
        db_session, user, draft(tuesday, frequency="weekly", weekdays=[4, 0])
    )
    assert event.recurrence_rule == "FREQ=WEEKLY;BYDAY=MO,FR"
    assert dates(days_of(MONDAY, 14)) == [
        date(2026, 12, 25),
        date(2026, 12, 28),
        date(2027, 1, 1),
    ]


def test_weekly_without_chosen_weekdays_keeps_the_weekday_of_the_first_day(db_session, user):
    event = event_service.create_event(db_session, user, draft(frequency="weekly"))
    assert event.recurrence_rule == "FREQ=WEEKLY;BYDAY=MO"


def test_monthly_event_on_the_31st_falls_on_the_last_day_of_short_months():
    rule = recurrence.build_rule(Recurrence(frequency="monthly"), date(2027, 1, 31))
    found = recurrence.days_between(rule, date(2027, 1, 31), date(2027, 1, 1), date(2027, 4, 30))
    assert [(day.month, day.day) for day in found] == [(1, 31), (2, 28), (3, 31), (4, 30)]


@pytest.mark.parametrize(
    "pattern",
    [
        Recurrence(frequency="daily"),
        Recurrence(frequency="weekly", weekdays=[1, 6], until=date(2027, 2, 3)),
        Recurrence(frequency="monthly", until=date(2027, 12, 31)),
    ],
)
def test_rule_can_be_read_back_into_the_form(pattern):
    assert recurrence.read_rule(recurrence.build_rule(pattern, MONDAY)) == pattern


def test_series_that_ends_before_its_first_occurrence_is_refused(db_session, user):
    pattern = {"frequency": "weekly", "weekdays": [6], "until": date(2026, 12, 24)}
    with pytest.raises(event_service.EmptyRecurrenceError):
        event_service.create_event(db_session, user, draft(**pattern))


def test_repeating_event_cannot_last_longer_than_a_month():
    with pytest.raises(ValidationError):
        draft(length=32, frequency="daily")


def test_local_time_survives_summer_time_change(db_session, make_user):
    # New York đổi giờ ngày 14/3/2027: 9h sáng là 14h UTC trước đó, 13h UTC sau đó
    user = make_user("newyork@example.com", timezone="America/New_York")
    event_service.create_event(db_session, user, draft(date(2027, 3, 8), frequency="weekly"))
    days = event_service.list_calendar_days(db_session, user, date(2027, 3, 8), 14)
    starts = [item.starts_at for day in days for item in day.occurrences]
    assert [moment.hour for moment in starts] == [9, 9]
    assert [moment.astimezone(UTC).hour for moment in starts] == [14, 13]


def test_occurrences_follow_the_event_timezone_when_the_viewer_moves(db_session, user, days_of):
    # 9h sáng thứ Hai ở Việt Nam là 21h tối Chủ Nhật ở New York
    event_service.create_event(db_session, user, draft(frequency="weekly"))
    user.timezone = "America/New_York"
    assert days_of(date(2026, 12, 22)) == [(date(2026, 12, 27), "21:00 - 22:00")]


def test_long_occurrence_started_before_the_week_is_still_shown(db_session, user, days_of):
    first_day = date(2026, 11, 20)
    event_service.create_event(
        db_session, user, draft(first_day, start=None, length=2, frequency="monthly")
    )
    assert days_of(MONDAY) == [(MONDAY, "Cả ngày"), (date(2026, 12, 22), "Cả ngày")]


def test_changing_one_occurrence_leaves_the_others(db_session, user, days_of):
    event = event_service.create_event(db_session, user, draft(frequency="weekly"))
    next_monday = date(2026, 12, 28)
    changed = event_service.update_occurrence(
        db_session, user, event.id, next_monday, draft(date(2026, 12, 29), 14, "họp dời")
    )
    assert (changed.title, changed.original_date) == ("họp dời", next_monday)
    assert days_of(MONDAY, 21) == [
        (MONDAY, "09:00 - 10:00"),
        (date(2026, 12, 29), "14:00 - 15:00"),
        (date(2027, 1, 4), "09:00 - 10:00"),
    ]
    again = event_service.update_occurrence(
        db_session, user, event.id, next_monday, draft(date(2026, 12, 30), None)
    )
    assert (again.first_day, again.starts_at) == (date(2026, 12, 30), None)


def test_occurrence_moved_past_the_end_of_the_series_is_shown(db_session, user, days_of):
    event = event_service.create_event(db_session, user, draft(frequency="weekly", until=MONDAY))
    event_service.update_occurrence(db_session, user, event.id, MONDAY, draft(date(2027, 2, 1)))
    assert days_of(MONDAY) == []
    assert dates(days_of(date(2027, 2, 1))) == [date(2027, 2, 1)]


def test_cancelled_occurrence_is_gone_but_the_rest_stay(db_session, user, days_of):
    event = event_service.create_event(db_session, user, draft(frequency="daily"))
    tuesday = date(2026, 12, 22)
    event_service.update_occurrence(db_session, user, event.id, tuesday, draft(tuesday, 15))
    event_service.cancel_occurrence(db_session, user, event.id, tuesday)
    assert dates(days_of(MONDAY, 3)) == [MONDAY, date(2026, 12, 23)]
    with pytest.raises(event_service.EventNotFoundError):
        event_service.cancel_occurrence(db_session, user, event.id, tuesday)


@pytest.mark.parametrize("day", [date(2026, 12, 14), date(2026, 12, 22), date(9999, 12, 27)])
def test_day_outside_the_series_is_not_an_occurrence(db_session, user, day):
    event = event_service.create_event(db_session, user, draft(frequency="weekly"))
    with pytest.raises(event_service.EventNotFoundError):
        event_service.get_occurrence(db_session, user, event.id, day)


def test_changing_the_series_keeps_only_exceptions_that_still_belong(db_session, user, days_of):
    event = event_service.create_event(db_session, user, draft(frequency="weekly", weekdays=[0, 2]))
    event_service.cancel_occurrence(db_session, user, event.id, MONDAY)
    event_service.cancel_occurrence(db_session, user, event.id, date(2026, 12, 23))
    event_service.update_event(db_session, user, event.id, draft(start=8, frequency="weekly"))
    assert days_of(MONDAY, 14) == [(date(2026, 12, 28), "08:00 - 09:00")]
    exceptions = db_session.exec(select(ScheduleEventException)).all()
    assert [exception.original_date for exception in exceptions] == [MONDAY]


def test_series_can_become_a_single_event_and_be_deleted(db_session, user, days_of):
    event = event_service.create_event(db_session, user, draft(frequency="daily"))
    event_service.cancel_occurrence(db_session, user, event.id, date(2026, 12, 22))
    event_service.update_event(db_session, user, event.id, draft())
    assert dates(days_of(MONDAY)) == [MONDAY]

    event_service.update_event(db_session, user, event.id, draft(frequency="daily"))
    event_service.cancel_occurrence(db_session, user, event.id, date(2026, 12, 22))
    event_service.delete_event(db_session, user.id, event.id)
    assert db_session.exec(select(ScheduleEventException)).all() == []


def test_first_occurrence_is_stored_in_utc(db_session, user):
    event = event_service.create_event(db_session, user, draft(frequency="weekly"))
    assert as_utc(event.starts_at) == datetime(2026, 12, 21, 2, tzinfo=UTC)


@pytest.mark.parametrize(
    "columns",
    [
        {"is_cancelled": False},
        {"is_cancelled": True, "title": "còn tên"},
        {"is_cancelled": False, "title": "thiếu ngày kết thúc", "start_date": MONDAY},
    ],
)
def test_database_refuses_half_filled_exceptions(db_session, user, columns):
    event = event_service.create_event(db_session, user, draft(frequency="daily"))
    db_session.add(ScheduleEventException(event_id=event.id, original_date=MONDAY, **columns))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
