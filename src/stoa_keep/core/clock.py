"""Nơi duy nhất tính "bây giờ" và "hôm nay" (ADR-0006).

Ba loại thời gian trong app:
- Thời điểm tuyệt đối (lúc tạo bản ghi, lúc đăng nhập): `datetime` có múi giờ, lưu ở UTC.
- Ngày theo lịch (ngày tiêu tiền, ngày của bài suy ngẫm): `date`, không gắn giờ.
- Quy tắc theo giờ địa phương (sự kiện lặp): RRULE kèm tên múi giờ IANA (làm ở Sprint 3).

**Ngày logic**: một ngày kết thúc lúc `day_start_hour` giờ sáng hôm sau, không phải lúc nửa đêm.
Người dùng hay viết tổng kết lúc 0h30; trong đầu họ đó vẫn là "tối nay". Với giờ cắt 4:
0h30 ngày 17 vẫn là ngày 16, 4h00 ngày 17 mới là ngày 17.

Các hàm nhận `now` làm tham số (mặc định là đồng hồ thật) để test được mọi thời điểm mà không phải
chờ tới 0h30 hay giả lập đồng hồ hệ thống.
"""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from stoa_keep.core.config import get_settings


def utc_now() -> datetime:
    """Thời điểm hiện tại, có múi giờ UTC. Dùng hàm này thay cho `datetime.now()`."""
    return datetime.now(UTC)


def as_utc(moment: datetime) -> datetime:
    """Gắn múi giờ UTC cho thời điểm đọc từ SQLite, nơi không lưu múi giờ. Postgres thì có sẵn."""
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def to_local(moment: datetime, timezone: str) -> datetime:
    """Đổi một thời điểm sang giờ địa phương để hiển thị. `moment` phải có múi giờ."""
    if moment.tzinfo is None:
        raise ValueError(
            "Thời điểm phải có múi giờ (tzinfo); dùng utc_now() thay cho datetime.now()"
        )
    return moment.astimezone(ZoneInfo(timezone))


def logical_date(moment: datetime, timezone: str, day_start_hour: int) -> date:
    """Ngày logic của một thời điểm: lấy giờ địa phương, lùi `day_start_hour` giờ, rồi lấy ngày."""
    if not 0 <= day_start_hour <= 23:
        raise ValueError("day_start_hour phải từ 0 đến 23")
    return (to_local(moment, timezone) - timedelta(hours=day_start_hour)).date()


def logical_day_bounds(day: date, timezone: str, day_start_hour: int) -> tuple[datetime, datetime]:
    """Lúc bắt đầu và lúc kết thúc (không tính) của một ngày logic, theo UTC để so với database."""
    start, end = (
        datetime.combine(item, time(day_start_hour), ZoneInfo(timezone)).astimezone(UTC)
        for item in (day, day + timedelta(days=1))
    )
    return start, end


def logical_today(
    timezone: str | None = None,
    day_start_hour: int | None = None,
    now: datetime | None = None,
) -> date:
    """ "Hôm nay" theo ngày logic. Thiếu tham số nào thì lấy mặc định từ cấu hình."""
    settings = get_settings()
    return logical_date(
        now or utc_now(),
        timezone or settings.timezone,
        settings.day_start_hour if day_start_hour is None else day_start_hour,
    )
