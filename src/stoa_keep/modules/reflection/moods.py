"""Năm mức tâm trạng (REF-03), mỗi mức một màu lửa của ngọn đèn đêm đó. Database chỉ lưu con số."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Mood:
    name: str
    color: str


MOODS = {
    1: Mood("Nặng nề", "#8d92c4"),
    2: Mood("Hơi buồn", "#6fa3c4"),
    3: Mood("Bình thường", "#b9ae92"),
    4: Mood("Dễ chịu", "#e0ac3a"),
    5: Mood("Rất vui", "#e27f45"),
}
