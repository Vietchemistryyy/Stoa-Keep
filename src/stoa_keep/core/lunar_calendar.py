"""Đổi ngày âm lịch Việt Nam sang dương lịch (ADR-0011).

Âm lịch Việt Nam tính theo giờ UTC+7, Trung Quốc theo UTC+8. Khi trăng mới rơi vào giữa hai nửa đêm
đó thì hai lịch lệch nhau một ngày (Tết 2007, 2030), có khi cả tháng (Tết 1985), nên phải tự tính
chứ không lấy lịch Trung Quốc.

Quy tắc: ngày mùng 1 là ngày có trăng mới; tháng 11 là tháng chứa Đông chí; nếu giữa hai tháng 11 có
13 tháng thì tháng đầu tiên không chứa trung khí là tháng nhuận. Cách tính theo Hồ Ngọc Đức, "Thuật
toán tính âm lịch", dùng công thức vị trí mặt trăng và mặt trời của Jean Meeus, "Astronomical
Algorithms" (1998). Sai số vài phút, đủ dùng cho năm 1900 tới 2100.
"""

from datetime import date, timedelta
from functools import lru_cache
from math import floor, pi, radians, sin

SYNODIC_MONTH = 29.530588861  # số ngày trung bình giữa hai lần trăng mới


def _julian_day_number(day: date) -> int:
    return day.toordinal() + 1_721_425


def _date_from_julian_day_number(number: int) -> date:
    return date.fromordinal(number - 1_721_425)


def _new_moon_day(index: int) -> int:
    """Ngày Julius, theo giờ UTC+7, của lần trăng mới thứ `index` kể từ đầu năm 1900."""
    century = index / 1236.85
    mean = (
        2_415_020.75933
        + 29.53058868 * index
        + 0.0001178 * century**2
        - 0.000000155 * century**3
        + 0.00033 * sin(radians(166.56 + 132.87 * century - 0.009173 * century**2))
    )
    sun = radians(359.2242 + 29.10535608 * index - 0.0000333 * century**2)
    moon = radians(306.0253 + 385.81691806 * index + 0.0107306 * century**2)
    latitude = radians(21.2964 + 390.67050646 * index - 0.0016528 * century**2)
    correction = (
        (0.1734 - 0.000393 * century) * sin(sun)
        + 0.0021 * sin(2 * sun)
        - 0.4068 * sin(moon)
        + 0.0161 * sin(2 * moon)
        - 0.0004 * sin(3 * moon)
        + 0.0104 * sin(2 * latitude)
        - 0.0051 * sin(sun + moon)
        - 0.0074 * sin(sun - moon)
        + 0.0004 * sin(2 * latitude + sun)
        - 0.0004 * sin(2 * latitude - sun)
        - 0.0006 * sin(2 * latitude + moon)
        + 0.0010 * sin(2 * latitude - moon)
        + 0.0005 * sin(2 * moon + sun)
    )
    # Đồng hồ thiên văn lệch dần so với giờ dân dụng vì Trái Đất quay chậm lại
    clock_drift = -0.000278 + 0.000265 * century + 0.000262 * century**2
    return floor(mean + correction - clock_drift + 0.5 + 7 / 24)


def _solar_sector(day_number: int) -> int:
    """Hoàng kinh mặt trời lúc 0 giờ (UTC+7), chia thành 12 cung 30 độ; Đông chí mở đầu cung 9."""
    century = (day_number - 0.5 - 7 / 24 - 2_451_545.0) / 36_525
    anomaly = radians(357.52910 + 35_999.05030 * century - 0.0001559 * century**2)
    longitude = radians(
        280.46645
        + 36_000.76983 * century
        + 0.0003032 * century**2
        + (1.914600 - 0.004817 * century - 0.000014 * century**2) * sin(anomaly)
        + (0.019993 - 0.000101 * century) * sin(2 * anomaly)
        + 0.000290 * sin(3 * anomaly)
    )
    return floor((longitude % (2 * pi)) / (pi / 6))


def _eleventh_month_index(year: int) -> int:
    """Thứ tự của lần trăng mới mở đầu tháng 11 âm lịch, tháng chứa Đông chí của `year`."""
    index = floor((_julian_day_number(date(year, 12, 31)) - 2_415_021) / SYNODIC_MONTH)
    return index if _solar_sector(_new_moon_day(index)) < 9 else index - 1


def _leap_month_offset(eleventh_month: int) -> int:
    """Tháng nhuận đứng thứ mấy sau tháng 11: tháng đầu tiên mà mặt trời không sang cung mới."""
    offset = 1
    while _solar_sector(_new_moon_day(eleventh_month + offset)) != _solar_sector(
        _new_moon_day(eleventh_month + offset + 1)
    ):
        offset += 1
    return offset


@lru_cache(maxsize=512)
def lunar_to_solar(lunar_year: int, month: int, day: int) -> date:
    """Ngày dương lịch của một ngày âm lịch. Tháng có nhuận thì lấy tháng thường."""
    start_year = lunar_year - 1 if month < 11 else lunar_year
    eleventh_month = _eleventh_month_index(start_year)
    offset = month + 1 if month < 11 else month - 11
    has_leap_month = _eleventh_month_index(start_year + 1) - eleventh_month == 13
    if has_leap_month and offset >= _leap_month_offset(eleventh_month):
        offset += 1
    return _date_from_julian_day_number(_new_moon_day(eleventh_month + offset)) + timedelta(
        days=day - 1
    )
