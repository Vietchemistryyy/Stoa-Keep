"""Quy tắc lặp của sự kiện, viết theo RFC 5545 và tính bằng `dateutil.rrule` (ADR-0008).

Quy tắc chỉ sinh ra ngày. Giờ được ghép vào sau, theo giờ địa phương của sự kiện, nên "9h sáng" vẫn
là 9h sáng khi đổi giờ mùa hè, và sự kiện cả ngày dùng chung được.
"""

from collections.abc import Iterator
from datetime import date, datetime, time

from dateutil.rrule import rrulestr

from stoa_keep.modules.schedule.schemas import Recurrence

WEEKDAY_CODES = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")


def build_rule(recurrence: Recurrence, first_day: date) -> str:
    """Hằng tuần không chọn thứ thì lặp vào thứ của ngày đầu; hằng tháng theo ngày trong tháng."""
    parts = [f"FREQ={recurrence.frequency.upper()}"]
    if recurrence.frequency == "weekly":
        weekdays = sorted(set(recurrence.weekdays)) or [first_day.weekday()]
        parts.append("BYDAY=" + ",".join(WEEKDAY_CODES[weekday] for weekday in weekdays))
    elif recurrence.frequency == "monthly" and first_day.day > 28:
        # Ngày lớn nhất còn có trong tháng: lặp ngày 31 thì tháng 2 rơi vào 28 hoặc 29
        month_days = ",".join(str(number) for number in range(28, first_day.day + 1))
        parts.append(f"BYMONTHDAY={month_days};BYSETPOS=-1")
    elif recurrence.frequency == "monthly":
        parts.append(f"BYMONTHDAY={first_day.day}")
    if recurrence.until:
        parts.append(f"UNTIL={recurrence.until:%Y%m%d}")
    return ";".join(parts)


def read_rule(rule: str) -> Recurrence:
    """Đọc lại quy tắc do `build_rule` viết, để đưa vào form sửa."""
    parts = dict(part.split("=") for part in rule.split(";"))
    until = parts.get("UNTIL")
    return Recurrence.model_validate(
        {
            "frequency": parts["FREQ"].lower(),
            "weekdays": [WEEKDAY_CODES.index(code) for code in parts.get("BYDAY", "").split(",")]
            if "BYDAY" in parts
            else [],
            "until": f"{until[:4]}-{until[4:6]}-{until[6:]}" if until else None,
        }
    )


def iterate_days(rule: str, first_day: date) -> Iterator[date]:
    """Các ngày của chuỗi, từ ngày đầu trở đi. Có thể vô hạn."""
    return (moment.date() for moment in rrulestr(rule, dtstart=datetime.combine(first_day, time())))


def days_between(rule: str, first_day: date, start: date, end: date) -> list[date]:
    """Các ngày của chuỗi nằm trong khoảng, tính cả hai đầu."""
    days = rrulestr(rule, dtstart=datetime.combine(first_day, time()))
    return [
        moment.date()
        for moment in days.between(
            datetime.combine(start, time()), datetime.combine(end, time()), inc=True
        )
    ]


def describe(recurrence: Recurrence) -> str:
    if recurrence.frequency == "daily":
        text = "Lặp hằng ngày"
    elif recurrence.frequency == "monthly":
        text = "Lặp hằng tháng"
    else:
        names = ("T2", "T3", "T4", "T5", "T6", "T7", "CN")
        text = "Lặp hằng tuần: " + ", ".join(names[weekday] for weekday in recurrence.weekdays)
    return f"{text}, tới {recurrence.until:%d/%m/%Y}" if recurrence.until else text
