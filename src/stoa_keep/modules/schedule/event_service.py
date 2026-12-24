"""Sự kiện, sự kiện lặp lại và lịch (SCH-04, SCH-05). Không biết gì về HTTP.

Người dùng nghĩ bằng ngày giờ địa phương (`EventDraft`, `EventOccurrence`); database lưu thời điểm
UTC cho sự kiện có giờ và ngày theo lịch cho sự kiện cả ngày (ADR-0006).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, and_, or_
from sqlmodel import Session, col, select

from stoa_keep.core.clock import as_utc, to_local
from stoa_keep.core.daily_review import DailyReviewSection
from stoa_keep.core.users import User
from stoa_keep.modules.schedule import recurrence
from stoa_keep.modules.schedule.models import ScheduleEvent, ScheduleEventException
from stoa_keep.modules.schedule.schemas import EventDraft
from stoa_keep.modules.schedule.service import ScheduleError

REVIEW_SECTION = DailyReviewSection(
    key="events",
    title="Lịch trong ngày",
    order=15,
    partial_path="/schedule/partials/daily-events",
)


class EventNotFoundError(ScheduleError):
    def __init__(self) -> None:
        super().__init__("Không tìm thấy sự kiện này")


class EmptyRecurrenceError(ScheduleError):
    def __init__(self) -> None:
        super().__init__("Chưa tới lần nào đã hết ngày lặp. Hãy chọn ngày muộn hơn.")


@dataclass(frozen=True)
class EventOccurrence:
    """Một sự kiện nhìn theo giờ của người xem. `starts_at`, `ends_at` trống là cả ngày.

    Sự kiện lặp thì đây là một lần của nó: `original_date` cho biết lần nào, `repeat_label` nói
    cách lặp.
    """

    event_id: int
    title: str
    first_day: date
    last_day: date
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    original_date: date | None = None
    repeat_label: str = ""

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


def _apply_span(
    target: ScheduleEvent | ScheduleEventException, draft: EventDraft, timezone: str
) -> None:
    target.title = draft.title
    target.starts_at = target.ends_at = target.start_date = target.end_date = None
    if draft.start_time is None or draft.end_time is None:
        target.start_date, target.end_date = draft.first_day, draft.last_day
    else:
        target.starts_at, target.ends_at = _local_span_to_utc(
            datetime.combine(draft.first_day, draft.start_time),
            datetime.combine(draft.last_day, draft.end_time),
            timezone,
        )


def _apply_draft(event: ScheduleEvent, draft: EventDraft, timezone: str) -> None:
    """Ngày bắt đầu không khớp quy tắc (ghi thứ Ba, lặp thứ Hai) thì dời tới lần đầu tiên khớp."""
    rule = ends_on = None
    if draft.recurrence:
        rule = recurrence.build_rule(draft.recurrence, draft.first_day)
        first_day = next(recurrence.iterate_days(rule, draft.first_day), None)
        if first_day is None:
            raise EmptyRecurrenceError()
        length = draft.last_day - draft.first_day
        if draft.recurrence.until:
            ends_on = max(recurrence.iterate_days(rule, first_day)) + length
        draft = draft.model_copy(update={"first_day": first_day, "last_day": first_day + length})
    event.timezone = timezone
    event.recurrence_rule = rule
    event.recurrence_ends_on = ends_on
    _apply_span(event, draft, timezone)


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
    """Sửa sự kiện, hoặc cả chuỗi. Những lần đã sửa hay bỏ riêng vẫn giữ, trừ khi quy tắc mới không
    còn sinh ra ngày của lần đó."""
    event = get_event(session, user.id, event_id)
    _apply_draft(event, draft, user.timezone)
    for exception in session.exec(
        select(ScheduleEventException).where(ScheduleEventException.event_id == event.id)
    ).all():
        if not _has_day(event, exception.original_date):
            session.delete(exception)
    return _save(session, event)


def delete_event(session: Session, user_id: int, event_id: int) -> None:
    """Xóa sự kiện; sự kiện lặp thì xóa cả chuỗi, kể cả những lần đã sửa riêng."""
    session.delete(get_event(session, user_id, event_id))
    session.commit()


def _as_occurrence(
    span: ScheduleEvent | ScheduleEventException,
    event_id: int,
    timezone: str,
    original_date: date | None = None,
    repeat_label: str = "",
) -> EventOccurrence:
    """Kết thúc đúng 0h thì không tính là chạm sang ngày hôm sau."""
    if span.start_date is not None and span.end_date is not None:
        first_day, last_day, starts_at, ends_at = span.start_date, span.end_date, None, None
    elif span.starts_at is not None and span.ends_at is not None:
        starts_at, ends_at = (
            to_local(as_utc(moment), timezone) for moment in (span.starts_at, span.ends_at)
        )
        first_day = starts_at.date()
        last_day = max(first_day, (ends_at - timedelta(microseconds=1)).date())
    else:
        raise ValueError(f"Sự kiện {event_id} không có giờ và cũng không có ngày")
    return EventOccurrence(
        event_id,
        span.title or "",
        first_day,
        last_day,
        starts_at,
        ends_at,
        original_date,
        repeat_label,
    )


def as_occurrence(event: ScheduleEvent, timezone: str) -> EventOccurrence:
    """Sự kiện theo giờ của người xem; sự kiện lặp thì là lần đầu tiên."""
    return _as_occurrence(event, event.id, timezone)


# ---------- Các lần của chuỗi lặp ----------


def _has_day(event: ScheduleEvent, day: date) -> bool:
    if event.recurrence_rule is None or day.year > 2100:
        return False
    first_day = as_occurrence(event, event.timezone).first_day
    return bool(recurrence.days_between(event.recurrence_rule, first_day, day, day))


def _repeat_label(event: ScheduleEvent) -> str:
    if event.recurrence_rule is None:
        return ""
    return recurrence.describe(recurrence.read_rule(event.recurrence_rule))


def _occurrence_on(event: ScheduleEvent, original_date: date, timezone: str) -> EventOccurrence:
    """Lần rơi vào `original_date`: ghép giờ địa phương của sự kiện vào ngày đó rồi đổi múi giờ."""
    first = as_occurrence(event, event.timezone)
    offset = original_date - first.first_day
    span = ScheduleEvent(title=event.title, user_id=event.user_id, timezone=event.timezone)
    if first.starts_at is None or first.ends_at is None:
        span.start_date, span.end_date = first.first_day + offset, first.last_day + offset
    else:
        span.starts_at, span.ends_at = _local_span_to_utc(
            first.starts_at.replace(tzinfo=None) + offset,
            first.ends_at.replace(tzinfo=None) + offset,
            event.timezone,
        )
    return _as_occurrence(span, event.id, timezone, original_date, _repeat_label(event))


def _find_exception(
    session: Session, event_id: int, original_date: date
) -> ScheduleEventException | None:
    return session.exec(
        select(ScheduleEventException).where(
            ScheduleEventException.event_id == event_id,
            ScheduleEventException.original_date == original_date,
        )
    ).first()


def get_occurrence(
    session: Session, user: User, event_id: int, original_date: date
) -> EventOccurrence:
    """Một lần của chuỗi lặp. Ngày không thuộc chuỗi hoặc lần đã bỏ thì báo `EventNotFoundError`."""
    event = get_event(session, user.id, event_id)
    exception = _find_exception(session, event.id, original_date)
    if not _has_day(event, original_date) or (exception and exception.is_cancelled):
        raise EventNotFoundError()
    if exception:
        return _as_occurrence(
            exception, event.id, user.timezone, original_date, _repeat_label(event)
        )
    return _occurrence_on(event, original_date, user.timezone)


def update_occurrence(
    session: Session, user: User, event_id: int, original_date: date, draft: EventDraft
) -> EventOccurrence:
    """Sửa riêng một lần, các lần khác giữ nguyên."""
    get_occurrence(session, user, event_id, original_date)
    exception = _find_exception(session, event_id, original_date) or ScheduleEventException(
        event_id=event_id, original_date=original_date, is_cancelled=False
    )
    _apply_span(exception, draft, user.timezone)
    session.add(exception)
    session.commit()
    return get_occurrence(session, user, event_id, original_date)


def cancel_occurrence(session: Session, user: User, event_id: int, original_date: date) -> None:
    """Bỏ riêng một lần, các lần khác giữ nguyên."""
    get_occurrence(session, user, event_id, original_date)
    exception = _find_exception(session, event_id, original_date) or ScheduleEventException(
        event_id=event_id, original_date=original_date, is_cancelled=True
    )
    exception.is_cancelled = True
    exception.title = None
    exception.starts_at = exception.ends_at = exception.start_date = exception.end_date = None
    session.add(exception)
    session.commit()


# ---------- Lịch ----------


@dataclass(frozen=True)
class _DayRange:
    """Khoảng ngày đang xem, tính cả hai đầu, kèm hai mốc UTC tương ứng theo giờ của người xem."""

    first_day: date
    last_day: date
    start: datetime
    end: datetime

    def touches(
        self, table: type[ScheduleEvent] | type[ScheduleEventException]
    ) -> ColumnElement[bool]:
        return or_(
            and_(col(table.starts_at) < self.end, col(table.ends_at) > self.start),
            and_(col(table.start_date) <= self.last_day, col(table.end_date) >= self.first_day),
        )


def _list_single_events(
    session: Session, user: User, day_range: _DayRange
) -> list[EventOccurrence]:
    events = session.exec(
        select(ScheduleEvent).where(
            ScheduleEvent.user_id == user.id,
            col(ScheduleEvent.recurrence_rule).is_(None),
            day_range.touches(ScheduleEvent),
        )
    ).all()
    return [as_occurrence(event, user.timezone) for event in events]


def _list_replaced_occurrences(
    session: Session, user: User, day_range: _DayRange
) -> list[EventOccurrence]:
    """Những lần đã sửa riêng, tìm theo ngày giờ mới vì có thể đã dời từ tuần khác tới."""
    rows = session.exec(
        select(ScheduleEventException, ScheduleEvent)
        .join(ScheduleEvent, col(ScheduleEvent.id) == col(ScheduleEventException.event_id))
        .where(ScheduleEvent.user_id == user.id, day_range.touches(ScheduleEventException))
    ).all()
    return [
        _as_occurrence(
            exception, event.id, user.timezone, exception.original_date, _repeat_label(event)
        )
        for exception, event in rows
    ]


def _list_regular_occurrences(
    session: Session, user: User, day_range: _DayRange
) -> list[EventOccurrence]:
    """Những lần theo đúng quy tắc. Khoảng tìm nới thêm một ngày mỗi đầu vì múi giờ của sự kiện
    có thể khác múi giờ của người xem."""
    one_day = timedelta(days=1)
    series = session.exec(
        select(ScheduleEvent).where(
            ScheduleEvent.user_id == user.id,
            col(ScheduleEvent.recurrence_rule).is_not(None),
            or_(
                col(ScheduleEvent.starts_at) < day_range.end,
                col(ScheduleEvent.start_date) <= day_range.last_day,
            ),
            or_(
                col(ScheduleEvent.recurrence_ends_on).is_(None),
                col(ScheduleEvent.recurrence_ends_on) >= day_range.first_day - one_day,
            ),
        )
    ).all()
    exceptions = {
        (exception.event_id, exception.original_date)
        for exception in session.exec(
            select(ScheduleEventException).where(
                col(ScheduleEventException.event_id).in_([event.id for event in series])
            )
        ).all()
    }
    occurrences = []
    for event in series:
        first = as_occurrence(event, event.timezone)
        days = recurrence.days_between(
            event.recurrence_rule or "",
            first.first_day,
            day_range.first_day - (first.last_day - first.first_day) - one_day,
            day_range.last_day + one_day,
        )
        occurrences += [
            _occurrence_on(event, day, user.timezone)
            for day in days
            if (event.id, day) not in exceptions
        ]
    return occurrences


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
    day_range = _DayRange(first_day, days[-1], start, end)
    occurrences = sorted(
        _list_single_events(session, user, day_range)
        + _list_replaced_occurrences(session, user, day_range)
        + _list_regular_occurrences(session, user, day_range),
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
