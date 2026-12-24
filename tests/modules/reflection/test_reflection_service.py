from datetime import UTC, date, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from stoa_keep.modules.reflection import service
from stoa_keep.modules.reflection.models import ReflectionEntry
from stoa_keep.modules.reflection.schemas import EntryContent

TUESDAY = date(2026, 12, 22)
# 0h30 ngày 23/12 giờ Việt Nam, theo ngày logic vẫn là tối 22/12
HALF_PAST_MIDNIGHT = datetime(2026, 12, 22, 17, 30, tzinfo=UTC)


@pytest.fixture
def user(make_user):
    return make_user()


def save(db_session, user, version=0, day=TUESDAY, **content):
    return service.save_entry(
        db_session, user, day, EntryContent(**content), version, now=HALF_PAST_MIDNIGHT
    )


def test_saving_again_updates_the_only_entry_of_the_day(db_session, user):
    first = save(db_session, user, did_well="Dậy sớm")
    assert first.version == 1
    second = save(db_session, user, version=1, did_well="Dậy sớm, đi bộ", mood=4)
    assert (second.id, second.version, second.mood) == (first.id, 2, 4)
    assert service.get_entry(db_session, user.id, TUESDAY).did_well == "Dậy sớm, đi bộ"


def test_older_version_does_not_overwrite_a_newer_one(db_session, user):
    save(db_session, user, did_well="bản một")
    save(db_session, user, version=1, did_well="viết trên điện thoại")
    with pytest.raises(service.EntryConflictError) as error:
        save(db_session, user, version=1, did_well="viết trên laptop")
    assert error.value.latest.did_well == "viết trên điện thoại"
    assert service.get_entry(db_session, user.id, TUESDAY).version == 2


def test_two_devices_starting_the_same_day_do_not_create_two_entries(db_session, user):
    save(db_session, user, did_well="điện thoại")
    with pytest.raises(service.EntryConflictError):
        save(db_session, user, did_well="laptop")


def test_repeating_a_save_whose_answer_was_lost_is_not_a_conflict(db_session, user):
    save(db_session, user, did_well="một")
    assert save(db_session, user, did_well="một").version == 1
    save(db_session, user, version=1, did_well="hai")
    assert save(db_session, user, version=1, did_well="hai").version == 2


def test_database_refuses_a_second_entry_for_the_same_day(db_session, user):
    db_session.add(ReflectionEntry(user_id=user.id, entry_date=TUESDAY))
    db_session.add(ReflectionEntry(user_id=user.id, entry_date=TUESDAY))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


@pytest.mark.parametrize("day", [date(2026, 12, 23), date(1, 1, 1)])
def test_cannot_write_for_a_day_that_has_not_come_or_is_too_old(db_session, user, day):
    with pytest.raises(service.DayNotAvailableError):
        save(db_session, user, day=day, did_well="x")


def test_entries_of_two_users_on_the_same_day_are_separate(db_session, user, make_user):
    other = make_user("other@example.com")
    save(db_session, user, did_well="của tôi")
    save(db_session, other, did_well="của người khác")
    assert service.get_entry(db_session, user.id, TUESDAY).did_well == "của tôi"
    assert service.get_entry(db_session, other.id, TUESDAY).did_well == "của người khác"


def test_week_runs_from_monday_and_ignores_blank_entries(db_session, user):
    save(db_session, user, mood=5)
    save(db_session, user, day=date(2026, 12, 21), did_well="  ")
    save(db_session, user, day=date(2026, 12, 20), did_well="tuần trước")
    week = service.week_of(db_session, user.id, TUESDAY)
    assert [item.day.day for item in week] == [21, 22, 23, 24, 25, 26, 27]
    assert [item.day.day for item in week if item.entry] == [22]


def test_month_lists_every_day_with_its_entry(db_session, user, make_user):
    save(db_session, user, mood=5)
    save(db_session, user, day=date(2026, 12, 1), did_well="đầu tháng")
    save(db_session, user, day=date(2026, 11, 30), did_well="tháng trước")
    save(db_session, make_user("other@example.com"), day=date(2026, 12, 3), did_well="người khác")
    month = service.month_of(db_session, user.id, TUESDAY)
    assert [item.day.day for item in month] == list(range(1, 32))
    assert [item.day.day for item in month if item.entry] == [1, 22]


def test_past_years_show_only_own_written_entries_of_the_same_day(db_session, user, make_user):
    for year, text in [(2026, "năm nay"), (2025, "năm ngoái"), (2024, "  "), (2023, "ba năm")]:
        save(db_session, user, day=TUESDAY.replace(year=year), did_well=text)
    save(db_session, user, day=date(2025, 12, 21), did_well="ngày khác")
    save(db_session, user, day=date(2025, 11, 22), did_well="tháng khác")
    save(db_session, make_user("other@example.com"), day=date(2022, 12, 22), did_well="người khác")
    past_entries = service.entries_in_past_years(db_session, user.id, TUESDAY)
    assert [entry.did_well for entry in past_entries] == ["năm ngoái", "ba năm"]


def test_leap_day_entry_comes_back_on_the_next_leap_day(db_session, user):
    save(db_session, user, day=date(2020, 2, 29), did_well="ngày nhuận")
    assert service.entries_in_past_years(db_session, user.id, date(2025, 2, 28)) == []
    assert len(service.entries_in_past_years(db_session, user.id, date(2024, 2, 29))) == 1
