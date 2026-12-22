"""Chọn chủ đề cho cảnh nền theo ngày: mùa trong năm, lễ Tết và các ngày đặc biệt (ADR-0011).

Ở đây chỉ có tên và thời gian của mỗi chủ đề. Hình vẽ nằm ở `web/templates/scenes/<key>.html`, màu ở
`web/static/scene-themes.css`. Thêm một dịp là thêm một mục vào `SCENE_THEMES` và hai phần đó.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from stoa_keep.core.clock import to_local, utc_now


@dataclass(frozen=True)
class SceneTheme:
    """Chủ đề bắt đầu `days_before` ngày trước và kết thúc `days_after` ngày sau ngày chính."""

    key: str
    name: str
    find_day: Callable[[int], date]
    days_before: int
    days_after: int
    priority: int  # hai dịp trùng ngày thì số lớn hơn được hiện

    def is_showing_on(self, day: date) -> bool:
        # Xét cả năm trước và năm sau vì có dịp kéo dài qua giao thừa
        return any(
            -self.days_before <= (day - self.find_day(year)) / timedelta(days=1) <= self.days_after
            for year in (day.year - 1, day.year, day.year + 1)
        )


SCENE_THEMES = {
    theme.key: theme
    for theme in (
        SceneTheme("christmas", "Giáng sinh", lambda year: date(year, 12, 25), 24, 1, 50),
    )
}


def today_in_vietnam(now: datetime | None = None) -> date:
    """Ngày lễ tính theo lịch và giờ Việt Nam, đổi lúc nửa đêm, nên không dùng ngày logic."""
    return to_local(now or utc_now(), "Asia/Ho_Chi_Minh").date()


def theme_for(day: date) -> SceneTheme | None:
    showing = [theme for theme in SCENE_THEMES.values() if theme.is_showing_on(day)]
    return max(showing, key=lambda theme: theme.priority, default=None)
