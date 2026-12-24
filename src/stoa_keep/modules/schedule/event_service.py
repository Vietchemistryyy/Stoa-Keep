"""Sự kiện và lịch (SCH-04). Không biết gì về HTTP.

Người dùng nghĩ bằng ngày giờ địa phương (`EventDraft`, `EventOccurrence`); database lưu thời điểm
UTC cho sự kiện có giờ và ngày theo lịch cho sự kiện cả ngày (ADR-0006).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import and_, or_
from sqlmodel import Session, col, select

from stoa_keep.core.clock import as_utc, to_local
from stoa_keep.core.users import User
from stoa_keep.modules.schedule.models import ScheduleEvent
from stoa_keep.modules.schedule.schemas import EventDraft
from stoa_keep.modules.schedule.service import ScheduleError


class EventNotFoundError(ScheduleError):
    def __init__(self) -> None:
        super().__init__("Không tìm thấy sự kiện này")


@dataclass(frozen=True)
class EventOccurrence:
    """Một sự kiện nhìn theo giờ của người xem. `starts_at`, `ends_at` trống là cả ngày."""

    event_id: int
    title: str
    first_day: date
    last_day: date
    starts_at: datetime | None = None
    ends_at: datetime | None = None

    def time_label(self, day: date) -> str:
        """Phần của sự kiện rơi vào một ngày; qua đêm thì mỗi ngày chỉ thấy phần của ngày đó."""
        if self.starts_at is None or self.ends_at is None:
            return "Cả ngày"
        starts_before = self.first_day < day
        ends_after = self.last_day > day
        if starts_before and ends_after:
            return "Cả ngày"
        if starts_before:
            return f"Đến {self.ends_at:%H:%M}"
        if ends_after:
            return f"Từ {self.starts_at:%H:%M}"
        return f"{self.starts_at:%H:%M} - {self.ends_at:%H:%M}"


@dataclass(frozen=True)
class CalendarDay:
    day: date
    occurrences: list[EventOccurrence]


def get_event(session: Session, user_id: int, event_id: int) -> ScheduleEvent:
    event = session.exec(
        select(ScheduleEvent).where(ScheduleEvent.id == event_id, ScheduleEvent.user_id == user_id)
    ).first()
    if event is None:
        raise EventNotFoundError()
    return event


def _local_span_to_utc(
    starts_at: datetime, ends_at: datetime, timezone: str
) -> tuple[datetime, datetime]:
    """Đổi khoảng giờ địa phương (chưa gắn múi giờ) sang UTC.

    Đúng đêm đổi giờ mùa hè, giờ kết thúc có thể rơi vào trước giờ bắt đầu; khi đó giữ độ dài
    đã ghi.
    """
    start, end = (
        moment.replace(tzinfo=ZoneInfo(timezone)).astimezone(UTC) for moment in (starts_at, ends_at)
    )
    return start, end if end > start else start + (ends_at - starts_at)


def _apply_draft(event: ScheduleEvent, draft: EventDraft, timezone: str) -> None:
    event.title = draft.title
    event.timezone = timezone
    event.starts_at = event.ends_at = event.start_date = event.end_date = None
    if draft.start_time is None or draft.end_time is None:
        event.start_date, event.end_date = draft.first_day, draft.last_day
    else:
        event.starts_at, event.ends_at = _local_span_to_utc(
            datetime.combine(draft.first_day, draft.start_time),
            datetime.combine(draft.last_day, draft.end_time),
            timezone,
        )


def _save(session: Session, event: ScheduleEvent) -> ScheduleEvent:
    session.add(event)
    session.commit()
    session.refresh(event)
    return event


def create_event(session: Session, user: User, draft: EventDraft) -> ScheduleEvent:
    event = ScheduleEvent(user_id=user.id, title=draft.title, timezone=user.timezone)
    _apply_draft(event, draft, user.timezone)
    return _save(session, event)


def update_event(session: Session, user: User, event_id: int, draft: EventDraft) -> ScheduleEvent:
    event = get_event(session, user.id, event_id)
    _apply_draft(event, draft, user.timezone)
    return _save(session, event)


def delete_event(session: Session, user_id: int, event_id: int) -> None:
    session.delete(get_event(session, user_id, event_id))
    session.commit()


def as_occurrence(event: ScheduleEvent, timezone: str) -> EventOccurrence:
    """Sự kiện theo giờ của người xem. Kết thúc đúng 0h thì không tính là chạm sang ngày hôm sau."""
    if event.start_date is not None and event.end_date is not None:
        return EventOccurrence(event.id, event.title, event.start_date, event.end_date)
    if event.starts_at is None or event.ends_at is None:
        raise ValueError(f"Sự kiện {event.id} không có giờ và cũng không có ngày")
    starts_at, ends_at = (
        to_local(as_utc(moment), timezone) for moment in (event.starts_at, event.ends_at)
    )
    last_day = max(starts_at.date(), (ends_at - timedelta(microseconds=1)).date())
    return EventOccurrence(event.id, event.title, starts_at.date(), last_day, starts_at, ends_at)


def list_calendar_days(
    session: Session, user: User, first_day: date, day_count: int
) -> list[CalendarDay]:
    """Các ngày liên tiếp kèm sự kiện chạm tới từng ngày: cả ngày đứng trước, rồi theo giờ bắt đầu.

    Lịch tính theo ngày bắt đầu lúc 0h chứ không theo ngày logic: 0h30 ngày 17 là của ngày 17.
    """
    days = [first_day + timedelta(days=offset) for offset in range(day_count)]
    start, end = (
        datetime.combine(day, time(), ZoneInfo(user.timezone)).astimezone(UTC)
        for day in (first_day, days[-1] + timedelta(days=1))
    )
    events = session.exec(
        select(ScheduleEvent).where(
            ScheduleEvent.user_id == user.id,
            or_(
                and_(col(ScheduleEvent.starts_at) < end, col(ScheduleEvent.ends_at) > start),
                and_(
                    col(ScheduleEvent.start_date) <= days[-1],
                    col(ScheduleEvent.end_date) >= first_day,
                ),
            ),
        )
    ).all()
    occurrences = sorted(
        (as_occurrence(event, user.timezone) for event in events),
        key=lambda item: (
            item.starts_at is not None,
            item.starts_at.timestamp() if item.starts_at else 0,
            item.event_id,
        ),
    )
    return [
        CalendarDay(day, [item for item in occurrences if item.first_day <= day <= item.last_day])
        for day in days
    ]
