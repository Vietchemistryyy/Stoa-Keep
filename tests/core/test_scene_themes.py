from datetime import UTC, date, datetime

from stoa_keep.core.scene_themes import SCENE_THEMES, SEASON_THEMES, today_in_vietnam


def test_every_month_belongs_to_exactly_one_season():
    months = [month for season in SEASON_THEMES for month in season.months]
    assert sorted(months) == list(range(1, 13))


def test_every_theme_has_its_own_greeting_that_fits_on_the_stone():
    greetings = [theme.greeting for theme in SCENE_THEMES.values()]
    assert len(set(greetings)) == len(greetings)
    assert [greeting for greeting in greetings if not 0 < len(greeting) <= 24] == []


def test_day_changes_at_midnight_in_vietnam():
    assert today_in_vietnam(datetime(2026, 11, 30, 16, 59, tzinfo=UTC)) == date(2026, 11, 30)
    assert today_in_vietnam(datetime(2026, 11, 30, 17, 0, tzinfo=UTC)) == date(2026, 12, 1)
