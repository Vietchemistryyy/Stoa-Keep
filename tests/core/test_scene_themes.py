from datetime import UTC, date, datetime

import pytest

from stoa_keep.core.scene_themes import theme_for, today_in_vietnam


@pytest.mark.parametrize(
    ("day", "is_christmas"),
    [
        (date(2026, 11, 30), False),
        (date(2026, 12, 1), True),
        (date(2026, 12, 25), True),
        (date(2026, 12, 26), True),
        (date(2026, 12, 27), False),
    ],
)
def test_christmas_runs_from_early_december(day, is_christmas):
    theme = theme_for(day)
    assert (theme is not None and theme.key == "christmas") == is_christmas


def test_day_changes_at_midnight_in_vietnam():
    assert today_in_vietnam(datetime(2026, 11, 30, 16, 59, tzinfo=UTC)) == date(2026, 11, 30)
    assert today_in_vietnam(datetime(2026, 11, 30, 17, 0, tzinfo=UTC)) == date(2026, 12, 1)
