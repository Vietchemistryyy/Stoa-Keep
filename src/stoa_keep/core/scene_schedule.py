"""Lịch hiện chủ đề của cảnh nền: mặc định trong `scene_themes`, cộng với lựa chọn của admin.

Database chỉ lưu những gì admin đã đổi. Chưa đổi gì thì mọi chủ đề chạy theo lịch mặc định.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import CheckConstraint
from sqlmodel import Field, Session, select

from stoa_keep.core.db import TimestampedModel
from stoa_keep.core.scene_themes import (
    EVENT_THEMES,
    SCENE_THEMES,
    SEASON_THEMES,
    EventTheme,
    SceneTheme,
)


class SceneThemeSetting(TimestampedModel, table=True):
    """Lựa chọn của admin cho một chủ đề. Mùa chỉ dùng `is_enabled`, số ngày để trống."""

    __tablename__ = "scene_theme_setting"
    __table_args__ = (
        CheckConstraint("days_before BETWEEN 0 AND 60", name="scene_theme_setting_days_before"),
        CheckConstraint("days_after BETWEEN 0 AND 60", name="scene_theme_setting_days_after"),
    )

    theme_key: str = Field(primary_key=True, max_length=30)
    is_enabled: bool = Field(nullable=False)
    days_before: int | None = Field(default=None)
    days_after: int | None = Field(default=None)


class SceneThemeChoice(TimestampedModel, table=True):
    """Chủ đề admin chọn cho mọi người, thay cho lịch. Không có dòng nào nghĩa là tự động."""

    __tablename__ = "scene_theme_choice"
    __table_args__ = (CheckConstraint("id = 1", name="scene_theme_choice_single_row"),)

    id: int = Field(default=1, primary_key=True, sa_column_kwargs={"autoincrement": False})
    theme_key: str = Field(max_length=30, nullable=False)
    shown_until: date | None = Field(default=None)


@dataclass(frozen=True)
class ThemePeriod:
    theme: EventTheme
    main_day: date
    first_day: date
    last_day: date

    def includes(self, day: date) -> bool:
        return self.first_day <= day <= self.last_day


@dataclass(frozen=True)
class SceneSchedule:
    settings: dict[str, SceneThemeSetting]
    choice: SceneThemeChoice | None

    def is_enabled(self, theme: SceneTheme) -> bool:
        setting = self.settings.get(theme.key)
        return setting is None or setting.is_enabled

    def period(self, theme: EventTheme, year: int) -> ThemePeriod:
        """Thời gian của dịp có ngày chính trong `year`, kể cả khi chủ đề đang tắt."""
        main_day = theme.find_day(year)
        setting = self.settings.get(theme.key)
        before, after = theme.days_before, theme.days_after
        if setting is not None and setting.days_before is not None:
            before = setting.days_before
        if setting is not None and setting.days_after is not None:
            after = setting.days_after
        return ThemePeriod(
            theme, main_day, main_day - timedelta(days=before), main_day + timedelta(days=after)
        )

    def forced_theme(self, day: date) -> SceneTheme | None:
        """Chủ đề admin đang chọn cho mọi người, nếu chưa hết hạn."""
        if self.choice is None or (self.choice.shown_until and day > self.choice.shown_until):
            return None
        return SCENE_THEMES.get(self.choice.theme_key)

    def scheduled_theme(self, day: date) -> SceneTheme | None:
        """Chủ đề theo lịch: dịp quan trọng nhất trong ngày, không có dịp nào thì theo mùa."""
        showing = [
            theme
            for theme in EVENT_THEMES
            if self.is_enabled(theme)
            # Có dịp kéo dài qua giao thừa nên xét cả năm trước và năm sau
            and any(
                self.period(theme, year).includes(day)
                for year in (day.year - 1, day.year, day.year + 1)
            )
        ]
        if showing:
            return max(showing, key=lambda theme: theme.importance)
        [season] = [theme for theme in SEASON_THEMES if day.month in theme.months]
        return season if self.is_enabled(season) else None

    def theme_on(self, day: date) -> SceneTheme | None:
        return self.forced_theme(day) or self.scheduled_theme(day)

    def next_event(self, day: date) -> tuple[EventTheme, date] | None:
        """Dịp kế tiếp theo lịch và ngày nó bắt đầu hiện, tìm trong một năm tới."""
        previous = self.scheduled_theme(day)
        for offset in range(1, 367):
            coming_day = day + timedelta(days=offset)
            theme = self.scheduled_theme(coming_day)
            if isinstance(theme, EventTheme) and theme != previous:
                return theme, coming_day
            previous = theme
        return None


def load_schedule(session: Session) -> SceneSchedule:
    settings = session.exec(select(SceneThemeSetting)).all()
    return SceneSchedule(
        {setting.theme_key: setting for setting in settings}, session.get(SceneThemeChoice, 1)
    )
