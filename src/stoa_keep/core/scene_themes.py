"""Các chủ đề của cảnh nền và thời gian của chúng: bốn mùa, lễ Tết và ngày đặc biệt (ADR-0011).

Ở đây chỉ có tên, lời chào và ngày. Hình vẽ của chủ đề nằm ở `web/templates/scenes/<key>.html`, màu
và chuyển động ở `web/static/scene-themes.css`. Thêm một dịp là thêm một mục vào
`EVENT_THEMES` và hai phần đó.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from stoa_keep.core.clock import to_local, utc_now
from stoa_keep.core.lunar_calendar import lunar_to_solar


class ThemeGroup(StrEnum):
    SEASON = "Mùa"
    VIETNAMESE = "Việt Nam"
    INTERNATIONAL = "Quốc tế"


@dataclass(frozen=True)
class SceneTheme:
    key: str
    name: str
    greeting: str  # lời khắc trên đá trong cảnh; tối đa 24 ký tự để vừa thanh xà
    group: ThemeGroup


@dataclass(frozen=True)
class SeasonTheme(SceneTheme):
    """Nền của những ngày không có dịp nào."""

    months: tuple[int, int, int]


@dataclass(frozen=True)
class EventTheme(SceneTheme):
    """Hiện từ `days_before` ngày trước tới `days_after` ngày sau ngày chính; admin chỉnh được."""

    day_label: str  # ngày chính theo cách gọi quen thuộc, âm lịch thì ghi rõ
    find_day: Callable[[int], date]
    days_before: int
    days_after: int
    importance: int  # hai dịp trùng ngày thì số lớn hơn được hiện


SEASON_THEMES = (
    SeasonTheme("spring", "Mùa xuân", "Chồi non, ngày mới", ThemeGroup.SEASON, (2, 3, 4)),
    SeasonTheme("summer", "Mùa hạ", "Nắng lên, lòng rộng mở", ThemeGroup.SEASON, (5, 6, 7)),
    SeasonTheme("autumn", "Mùa thu", "Lá rụng, lòng thảnh thơi", ThemeGroup.SEASON, (8, 9, 10)),
    SeasonTheme("winter", "Mùa đông", "Trời lạnh, nhà ấm", ThemeGroup.SEASON, (11, 12, 1)),
)

EVENT_THEMES = (
    EventTheme(
        key="new_year",
        name="Tết Dương lịch",
        greeting="Năm mới, khởi đầu mới",
        group=ThemeGroup.INTERNATIONAL,
        day_label="1/1",
        find_day=lambda year: date(year, 1, 1),
        days_before=5,
        days_after=2,
        importance=60,
    ),
    EventTheme(
        key="lunar_new_year",
        name="Tết Nguyên Đán",
        greeting="Cung chúc tân xuân",
        group=ThemeGroup.VIETNAMESE,
        day_label="Mùng 1 tháng Giêng âm lịch",
        find_day=lambda year: lunar_to_solar(year, 1, 1),
        # Tháng Chạp có năm 29, có năm 30 ngày; 8 ngày thì năm nào cũng có ngày Ông Công Ông Táo
        days_before=8,
        days_after=6,
        importance=100,
    ),
    EventTheme(
        key="valentine",
        name="Valentine",
        greeting="Thương nhau từ điều nhỏ",
        group=ThemeGroup.INTERNATIONAL,
        day_label="14/2",
        find_day=lambda year: date(year, 2, 14),
        days_before=3,
        days_after=0,
        importance=30,
    ),
    EventTheme(
        key="womens_day",
        name="Quốc tế Phụ nữ",
        greeting="Chúc phụ nữ luôn rạng rỡ",
        group=ThemeGroup.INTERNATIONAL,
        day_label="8/3",
        find_day=lambda year: date(year, 3, 8),
        days_before=3,
        days_after=0,
        importance=40,
    ),
    EventTheme(
        key="hung_kings",
        name="Giỗ Tổ Hùng Vương",
        greeting="Uống nước nhớ nguồn",
        group=ThemeGroup.VIETNAMESE,
        day_label="10/3 âm lịch",
        find_day=lambda year: lunar_to_solar(year, 3, 10),
        days_before=3,
        days_after=0,
        importance=90,
    ),
    EventTheme(
        key="reunification",
        name="Thống nhất đất nước và Quốc tế Lao động",
        greeting="Non sông liền một dải",
        group=ThemeGroup.VIETNAMESE,
        day_label="30/4 và 1/5",
        find_day=lambda year: date(year, 4, 30),
        days_before=3,
        days_after=1,
        importance=80,
    ),
    EventTheme(
        key="childrens_day",
        name="Quốc tế Thiếu nhi",
        greeting="Mãi giữ nụ cười trẻ thơ",
        group=ThemeGroup.INTERNATIONAL,
        day_label="1/6",
        find_day=lambda year: date(year, 6, 1),
        days_before=3,
        days_after=0,
        importance=40,
    ),
    EventTheme(
        key="vu_lan",
        name="Vu Lan",
        greeting="Công cha, nghĩa mẹ",
        group=ThemeGroup.VIETNAMESE,
        day_label="Rằm tháng 7 âm lịch",
        find_day=lambda year: lunar_to_solar(year, 7, 15),
        days_before=5,
        days_after=0,
        importance=60,
    ),
    EventTheme(
        key="national_day",
        name="Quốc khánh",
        greeting="Mừng Tết Độc lập",
        group=ThemeGroup.VIETNAMESE,
        day_label="2/9",
        find_day=lambda year: date(year, 9, 2),
        days_before=3,
        days_after=0,
        importance=80,
    ),
    EventTheme(
        key="mid_autumn",
        name="Tết Trung thu",
        greeting="Trăng tròn, đoàn viên",
        group=ThemeGroup.VIETNAMESE,
        day_label="Rằm tháng 8 âm lịch",
        find_day=lambda year: lunar_to_solar(year, 8, 15),
        days_before=9,
        days_after=0,
        importance=70,
    ),
    EventTheme(
        key="vietnamese_womens_day",
        name="Phụ nữ Việt Nam",
        greeting="Cảm ơn bà, cảm ơn mẹ",
        group=ThemeGroup.VIETNAMESE,
        day_label="20/10",
        find_day=lambda year: date(year, 10, 20),
        days_before=3,
        days_after=0,
        importance=40,
    ),
    EventTheme(
        key="halloween",
        name="Halloween",
        greeting="Cho kẹo hay bị ghẹo?",
        group=ThemeGroup.INTERNATIONAL,
        day_label="31/10",
        find_day=lambda year: date(year, 10, 31),
        days_before=6,
        days_after=0,
        importance=30,
    ),
    EventTheme(
        key="teachers_day",
        name="Nhà giáo Việt Nam",
        greeting="Nhớ ơn thầy cô",
        group=ThemeGroup.VIETNAMESE,
        day_label="20/11",
        find_day=lambda year: date(year, 11, 20),
        days_before=4,
        days_after=0,
        importance=40,
    ),
    EventTheme(
        key="christmas",
        name="Giáng sinh",
        greeting="Giáng sinh an lành",
        group=ThemeGroup.INTERNATIONAL,
        day_label="25/12",
        find_day=lambda year: date(year, 12, 25),
        days_before=24,
        days_after=1,
        importance=50,
    ),
)

SCENE_THEMES: dict[str, SceneTheme] = {
    theme.key: theme for theme in (*SEASON_THEMES, *EVENT_THEMES)
}


def today_in_vietnam(now: datetime | None = None) -> date:
    """Ngày lễ tính theo lịch và giờ Việt Nam, đổi lúc nửa đêm, nên không dùng ngày logic."""
    return to_local(now or utc_now(), "Asia/Ho_Chi_Minh").date()
