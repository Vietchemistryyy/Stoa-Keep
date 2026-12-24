"""Logic nghiệp vụ của module suy ngẫm. Không biết gì về HTTP.

Mọi hàm nhận user sở hữu và mọi truy vấn đều kèm `user_id` (ADR-0007). Không ghi log nội dung bài
viết (NFR-05).
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import extract
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, func, select, update

from stoa_keep.core.daily_review import DailyReviewSection
from stoa_keep.core.home_cards import HomeCard
from stoa_keep.core.journey import JourneyFigure
from stoa_keep.core.users import User, has_day_started, logical_today_for
from stoa_keep.modules.reflection.models import ReflectionEntry
from stoa_keep.modules.reflection.schemas import EntryContent

REVIEW_SECTION = DailyReviewSection(
    key="reflection",
    title="Suy ngẫm",
    order=40,
    partial_path="/reflection/partials/editor",
    scripts=("reflection-draft.js", "lamps.js"),
    is_wide=True,
)


class ReflectionError(ValueError):
    """Lỗi nghiệp vụ của module suy ngẫm; thông báo viết cho người dùng đọc."""


class DayNotAvailableError(ReflectionError):
    def __init__(self) -> None:
        super().__init__("Chỉ viết được cho hôm nay và những ngày đã qua.")


class EntryConflictError(ReflectionError):
    """Bài đã được lưu ở nơi khác sau khi người viết mở trang. `latest` là bản đang lưu."""

    def __init__(self, latest: ReflectionEntry) -> None:
        super().__init__("Bài này vừa được sửa ở nơi khác.")
        self.latest = latest


def ensure_day_is_available(user: User, day: date, now: datetime | None = None) -> None:
    if not has_day_started(user, day, now):
        raise DayNotAvailableError()


def get_entry(session: Session, user_id: int, day: date) -> ReflectionEntry | None:
    return session.exec(
        select(ReflectionEntry).where(
            ReflectionEntry.user_id == user_id, ReflectionEntry.entry_date == day
        )
    ).first()


def save_entry(
    session: Session,
    user: User,
    day: date,
    content: EntryContent,
    version: int,
    now: datetime | None = None,
) -> ReflectionEntry:
    """Lưu bài của một ngày nếu `version` vẫn là bản mới nhất, 0 nghĩa là chưa có bài.

    Kiểm tra và ghi nằm trong một câu lệnh, nên hai thiết bị lưu cùng lúc không ghi đè nhau. Có bản
    khác rồi thì báo `EntryConflictError`, trừ khi hai bản giống hệt: đó là lần lưu trước đã tới nơi
    mà trình duyệt không nhận được trả lời.
    """
    ensure_day_is_available(user, day, now)
    values = content.model_dump(include=set(EntryContent.model_fields))
    if version == 0:
        is_saved = _insert_entry(session, user.id, day, values)
    else:
        is_saved = _update_entry(session, user.id, day, values, version)
    entry = get_entry(session, user.id, day)
    if entry is None:  # bài đã bị xóa khỏi database sau khi người viết mở trang
        return save_entry(session, user, day, content, 0, now)
    if not is_saved and any(getattr(entry, name) != value for name, value in values.items()):
        raise EntryConflictError(entry)
    return entry


def _insert_entry(session: Session, user_id: int, day: date, values: dict[str, Any]) -> bool:
    session.add(ReflectionEntry(user_id=user_id, entry_date=day, **values))
    try:
        session.commit()
    except IntegrityError:  # ngày này đã có bài
        session.rollback()
        return False
    return True


def _update_entry(
    session: Session, user_id: int, day: date, values: dict[str, Any], version: int
) -> bool:
    result = session.exec(
        update(ReflectionEntry)
        .where(
            col(ReflectionEntry.user_id) == user_id,
            col(ReflectionEntry.entry_date) == day,
            col(ReflectionEntry.version) == version,
        )
        .values(**values, version=version + 1)
    )
    session.commit()
    return result.rowcount == 1


@dataclass(frozen=True)
class DayEntry:
    day: date
    entry: ReflectionEntry | None  # None khi chưa viết gì


def _entries_between(
    session: Session, user_id: int, first_day: date, last_day: date
) -> dict[date, ReflectionEntry]:
    """Các bài có nội dung trong khoảng ngày, tính cả hai đầu."""
    entries = session.exec(
        select(ReflectionEntry).where(
            ReflectionEntry.user_id == user_id,
            col(ReflectionEntry.entry_date).between(first_day, last_day),
        )
    )
    return {entry.entry_date: entry for entry in entries if not entry.is_blank}


def _days_between(
    session: Session, user_id: int, first_day: date, last_day: date
) -> list[DayEntry]:
    entries = _entries_between(session, user_id, first_day, last_day)
    days = [first_day + timedelta(days=n) for n in range((last_day - first_day).days + 1)]
    return [DayEntry(day=item, entry=entries.get(item)) for item in days]


def week_of(session: Session, user_id: int, day: date) -> list[DayEntry]:
    """Bảy ngày của tuần chứa `day`, từ thứ Hai tới Chủ Nhật."""
    monday = day - timedelta(days=day.weekday())
    return _days_between(session, user_id, monday, monday + timedelta(days=6))


def month_of(session: Session, user_id: int, day: date) -> list[DayEntry]:
    """Mọi ngày của tháng chứa `day`."""
    next_month = (day.replace(day=1) + timedelta(days=31)).replace(day=1)
    return _days_between(session, user_id, day.replace(day=1), next_month - timedelta(days=1))


def entries_in_past_years(session: Session, user_id: int, day: date) -> list[ReflectionEntry]:
    """Các bài có nội dung viết đúng ngày và tháng này ở những năm trước, năm gần nhất đứng đầu.

    Bài của 29/2 chỉ hiện lại vào 29/2 của năm nhuận sau.
    """
    entries = session.exec(
        select(ReflectionEntry)
        .where(
            ReflectionEntry.user_id == user_id,
            col(ReflectionEntry.entry_date) < day,
            extract("month", col(ReflectionEntry.entry_date)) == day.month,
            extract("day", col(ReflectionEntry.entry_date)) == day.day,
        )
        .order_by(col(ReflectionEntry.entry_date).desc())
    )
    return [entry for entry in entries if not entry.is_blank]


def journey_figure(session: Session, user: User) -> JourneyFigure:
    """Con số suy ngẫm trong hồ sơ, đăng ký trong main.py."""
    count = session.exec(
        select(func.count()).select_from(ReflectionEntry).where(ReflectionEntry.user_id == user.id)
    ).one()
    return JourneyFigure(count, "bài suy ngẫm đã viết")


def home_card(session: Session, user: User) -> HomeCard:
    """Thẻ suy ngẫm trên trang chủ, đăng ký trong main.py."""
    today = logical_today_for(user)
    entries = _entries_between(session, user.id, today.replace(day=1), today)
    return HomeCard(
        title="Suy ngẫm",
        tagline="Ngày trôi nhanh mấy, vẫn còn ở đây.",
        path="/reflection",
        figures=[
            ("Hôm nay", "Đã viết" if today in entries else "Chưa viết"),
            ("Tháng này", f"{len(entries)} bài"),
        ],
    )
