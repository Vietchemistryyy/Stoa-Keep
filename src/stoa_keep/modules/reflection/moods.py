"""Năm mức tâm trạng (REF-03), mỗi mức một kiểu thời tiết. Database chỉ lưu con số.

Nét vẽ dùng khung 24x24, cùng kiểu với `modules/expenses/category_icons.py`.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Mood:
    name: str
    color: str
    path: str


MOODS = {
    1: Mood(
        "Nặng nề",
        "#7f86ab",
        "M7 14a4 4 0 0 1 0-8 5 5 0 0 1 9.5-1A4.5 4.5 0 0 1 17 14M12 11l-3 5h4l-2 5",
    ),
    2: Mood(
        "Hơi buồn",
        "#6f9dba",
        "M7 14a4 4 0 0 1 0-8 5 5 0 0 1 9.5-1A4.5 4.5 0 0 1 17 14z"
        "M8 17l-1 3M12.5 17l-1 3M17 17l-1 3",
    ),
    3: Mood("Bình thường", "#a39c86", "M7 18a4 4 0 0 1 0-8 5 5 0 0 1 9.5-1A4.5 4.5 0 0 1 17 18z"),
    4: Mood(
        "Dễ chịu",
        "#cfa645",
        "M8 20a3 3 0 0 1 0-6 4 4 0 0 1 7.5-.5A3.3 3.3 0 0 1 16 20z"
        "M8 10.5a4 4 0 0 1 7.5-1M11.5 2v2M5 5l1.3 1.3M18 5l-1.3 1.3M3 11h2",
    ),
    5: Mood(
        "Rất vui",
        "#dd8a4b",
        "M12 7.5a4.5 4.5 0 1 0 0 9 4.5 4.5 0 0 0 0-9z"
        "M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.4 1.4M17.6 17.6L19 19M19 5l-1.4 1.4M6.4 17.6L5 19",
    ),
}
