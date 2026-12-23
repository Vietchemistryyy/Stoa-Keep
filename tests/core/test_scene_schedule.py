from datetime import date

import pytest

from stoa_keep.core.administration import (
    change_scene_theme,
    follow_scene_calendar,
    list_recent_actions,
    show_scene_theme,
)
from stoa_keep.core.lunar_calendar import lunar_to_solar
from stoa_keep.core.scene_schedule import load_schedule
from stoa_keep.core.scene_themes import SCENE_THEMES
from stoa_keep.core.users import grant_admin


@pytest.fixture
def admin(db_session, make_user):
    return grant_admin(db_session, make_user("admin@example.com").email)


def theme_key_on(session, day: date) -> str | None:
    theme = load_schedule(session).theme_on(day)
    return theme.key if theme else None


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 11, 30), "winter"),
        (date(2026, 12, 1), "christmas"),
        (date(2026, 12, 26), "christmas"),
        (date(2026, 12, 27), "new_year"),
        (date(2027, 1, 3), "new_year"),
        (date(2027, 1, 4), "winter"),
        (date(2026, 2, 10), "lunar_new_year"),  # 23 tháng Chạp, ngày Ông Công Ông Táo
        (date(2026, 2, 14), "lunar_new_year"),  # trùng Valentine, Tết quan trọng hơn
        (date(2027, 2, 14), "valentine"),
        (date(2026, 3, 8), "womens_day"),
        (date(2026, 4, 26), "hung_kings"),
        (date(2026, 5, 1), "reunification"),
        (date(2026, 6, 1), "childrens_day"),
        (date(2026, 7, 10), "summer"),
        (date(2026, 8, 27), "vu_lan"),
        (date(2026, 9, 2), "national_day"),
        (date(2026, 9, 25), "mid_autumn"),
        (date(2026, 10, 10), "autumn"),
        (date(2026, 10, 20), "vietnamese_womens_day"),
        (date(2026, 10, 31), "halloween"),
        (date(2026, 11, 20), "teachers_day"),
    ],
)
def test_calendar_chooses_theme_of_the_day(db_session, day, expected):
    assert theme_key_on(db_session, day) == expected


@pytest.mark.parametrize("year", range(2024, 2036))
def test_lunar_new_year_always_includes_kitchen_gods_day(db_session, year):
    assert theme_key_on(db_session, lunar_to_solar(year - 1, 12, 23)) == "lunar_new_year"


def test_disabled_theme_gives_way_to_the_next_one(db_session, admin):
    change_scene_theme(db_session, admin, SCENE_THEMES["lunar_new_year"], False, 8, 6)
    assert theme_key_on(db_session, date(2026, 2, 14)) == "valentine"
    assert theme_key_on(db_session, date(2026, 2, 17)) == "spring"


def test_disabled_season_shows_basic_scene(db_session, admin):
    change_scene_theme(db_session, admin, SCENE_THEMES["summer"], False)
    assert theme_key_on(db_session, date(2026, 7, 10)) is None


def test_admin_changes_how_long_a_theme_runs(db_session, admin):
    change_scene_theme(db_session, admin, SCENE_THEMES["valentine"], True, 0, 2)
    assert theme_key_on(db_session, date(2027, 2, 13)) != "valentine"
    assert theme_key_on(db_session, date(2027, 2, 16)) == "valentine"


def test_forced_theme_ends_after_its_last_day(db_session, admin):
    show_scene_theme(db_session, admin, SCENE_THEMES["mid_autumn"], date(2026, 12, 24))
    assert theme_key_on(db_session, date(2026, 12, 24)) == "mid_autumn"
    assert theme_key_on(db_session, date(2026, 12, 25)) == "christmas"


def test_forced_theme_without_end_stays_until_calendar_is_followed(db_session, admin):
    show_scene_theme(db_session, admin, SCENE_THEMES["mid_autumn"])
    assert theme_key_on(db_session, date(2027, 6, 1)) == "mid_autumn"
    follow_scene_calendar(db_session, admin)
    assert theme_key_on(db_session, date(2027, 6, 1)) == "childrens_day"


def test_next_event_skips_disabled_themes(db_session, admin):
    theme, first_day = load_schedule(db_session).next_event(date(2026, 12, 22))
    assert (theme.key, first_day) == ("new_year", date(2026, 12, 27))
    change_scene_theme(db_session, admin, SCENE_THEMES["new_year"], False, 5, 2)
    theme, first_day = load_schedule(db_session).next_event(date(2026, 12, 22))
    assert (theme.key, first_day) == ("lunar_new_year", date(2027, 1, 29))


def test_scene_changes_are_recorded(db_session, admin):
    change_scene_theme(db_session, admin, SCENE_THEMES["halloween"], False, 6, 0)
    show_scene_theme(db_session, admin, SCENE_THEMES["christmas"], date(2026, 12, 31))
    follow_scene_calendar(db_session, admin)
    follow_scene_calendar(db_session, admin)  # đã theo lịch rồi thì không có gì để ghi
    actions = list_recent_actions(db_session)
    assert [action.action for action in actions] == [
        "follow_scene_calendar",
        "show_scene_theme",
        "change_scene_theme",
    ]
    assert actions[1].detail == "Giáng sinh, đến hết 31/12/2026"
    assert "Halloween" in actions[2].detail
