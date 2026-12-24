"""Đọc và viết ngày giờ kiểu Việt Nam: 22/12/2026, Thứ Ba, 15:22.

Mọi ngày giờ người dùng nhìn thấy đều đi qua đây, để các trang không mỗi nơi viết một kiểu.
"""

import re
from datetime import date, datetime, time


def format_date(day: date) -> str:
    return day.strftime("%d/%m/%Y")


def format_weekday(day: date) -> str:
    return ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật")[
        day.weekday()
    ]


def format_time_and_date(moment: datetime) -> str:
    """`15:22, 22/12/2026`. `moment` phải được đổi sang giờ của người xem từ trước."""
    return f"{moment:%H:%M}, {format_date(moment)}"


def parse_date(text: str) -> date:
    """Đọc ngày gõ theo thứ tự ngày, tháng, năm: `22/12/2026`, `2-3-2026`, `22.12.2026`."""
    parts = re.fullmatch(r"\s*(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(\d{4})\s*", text)
    if parts is None:
        raise ValueError(f"Ngày không đúng dạng ngày/tháng/năm: {text!r}")
    day, month, year = (int(part) for part in parts.groups())
    return date(year, month, day)


def parse_time(text: str) -> time:
    """Đọc giờ theo kiểu 24 giờ: `8:30`, `8h30`, `8h`, `8`, và `0830` cho bàn phím chỉ có số."""
    parts = re.fullmatch(r"\s*(\d{1,2})(?:\s*[:h.]\s*(\d{2})|(\d{2})|\s*h)?\s*", text.lower())
    if parts is None:
        raise ValueError(f"Giờ không đúng dạng giờ:phút: {text!r}")
    hour, minute_after_mark, minute = parts.groups()
    return time(int(hour), int(minute_after_mark or minute or 0))
