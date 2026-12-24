from datetime import UTC, date, datetime, timedelta

import pytest

from stoa_keep.core.journey import build_journey
from stoa_keep.core.money import Money
from stoa_keep.core.own_corner import (
    InvalidDayStartHourError,
    InvalidInscriptionError,
    save_own_corner,
)
from stoa_keep.core.users import logical_today_for
from stoa_keep.modules.expenses import service as expenses
from stoa_keep.modules.reflection.schemas import EntryContent
from stoa_keep.modules.reflection.service import save_entry
from stoa_keep.modules.schedule.schemas import TaskDraft
from stoa_keep.modules.schedule.service import create_task, set_task_status


def test_inscription_is_tidied_and_blank_means_theme_greeting(db_session, make_user):
    user = make_user()
    save_own_corner(db_session, user, "  Hôm nay   là đủ ", 4)
    assert user.own_inscription == "Hôm nay là đủ"
    save_own_corner(db_session, user, "  ", 4)
    assert user.own_inscription is None


def test_invalid_corner_saves_nothing(db_session, make_user):
    user = make_user()
    with pytest.raises(InvalidInscriptionError, match="25 ký tự"):
        save_own_corner(db_session, user, "a" * 25, 6)
    with pytest.raises(InvalidDayStartHourError):
        save_own_corner(db_session, user, "Đủ", 24)
    db_session.refresh(user)
    assert (user.own_inscription, user.day_start_hour) == (None, 4)


def test_day_start_hour_decides_which_day_it_is(db_session, make_user):
    user = make_user()
    half_past_midnight = datetime(2026, 12, 23, 17, 30, tzinfo=UTC)  # 0h30 ngày 24 ở Việt Nam
    assert logical_today_for(user, half_past_midnight) == date(2026, 12, 23)
    save_own_corner(db_session, user, "", 0)
    assert logical_today_for(user, half_past_midnight) == date(2026, 12, 24)


def test_journey_counts_only_what_its_owner_did(db_session, make_user):
    viet, lan = make_user("viet@example.com"), make_user("lan@example.com")
    today = logical_today_for(viet)
    save_entry(db_session, viet, today, EntryContent(did_well="Dậy sớm"), 0)
    for title in ("Gọi cho mẹ", "Dọn bàn"):
        task = create_task(db_session, viet.id, TaskDraft(title=title))
    set_task_status(db_session, viet.id, task.id, "done")
    category = expenses.list_categories(db_session, viet.id)[0]
    for day in (today, today, today - timedelta(days=1)):
        draft = expenses.ExpenseDraft(
            category_id=category.id, amount=Money(20_000, "VND"), note="", spent_on=day
        )
        expenses.create_expense(db_session, viet, draft)

    assert [figure.value for figure in build_journey(db_session, viet)] == [1, 1, 1, 2]
    assert [figure.value for figure in build_journey(db_session, lan)] == [1, 0, 0, 0]


def test_first_day_of_the_journey_is_the_day_of_signing_up(db_session, make_user):
    user = make_user()
    user.created_at = datetime(2026, 12, 1, 3, tzinfo=UTC)
    [days, *_] = build_journey(db_session, user, now=datetime(2026, 12, 24, 3, tzinfo=UTC))
    assert days.value == 24
