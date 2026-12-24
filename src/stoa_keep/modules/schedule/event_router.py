"""Route của lịch: xem tuần và ngày, ghi, sửa, xóa sự kiện, sửa hoặc bỏ riêng một lần lặp.

Mọi thao tác là form thường gửi POST rồi chuyển về ngày của sự kiện; `hx-boost` trong template cho
HTMX gửi chính các form đó và chỉ thay phần lịch.
"""

from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import Field
from sqlmodel import Session

from stoa_keep.core.auth import CurrentUser, DatabaseSession
from stoa_keep.core.users import User, has_day_started, logical_today_for
from stoa_keep.core.vietnamese_dates import format_date, parse_date, parse_time
from stoa_keep.modules.schedule import event_service, recurrence
from stoa_keep.modules.schedule.models import ScheduleEvent
from stoa_keep.modules.schedule.schemas import EventDraft, Recurrence
from stoa_keep.modules.schedule.templating import templates

RepeatChoice = Literal["", "daily", "weekly", "monthly"]

router = APIRouter(prefix="/schedule", tags=["schedule"])


@dataclass(frozen=True)
class EventForm:
    """Nội dung form đúng như người dùng gõ, để hiện lại khi có ô chưa hợp lệ."""

    title: str = ""
    first_day: str = ""
    last_day: str = ""
    is_all_day: bool = False
    start_time: str = ""
    end_time: str = ""
    repeat: RepeatChoice = ""
    weekdays: list[int] = field(default_factory=list)
    repeat_until: str = ""


def _read_event_form(
    title: Annotated[str, Form()] = "",
    first_day: Annotated[str, Form()] = "",
    last_day: Annotated[str, Form()] = "",
    is_all_day: Annotated[bool, Form()] = False,
    start_time: Annotated[str, Form()] = "",
    end_time: Annotated[str, Form()] = "",
    repeat: Annotated[RepeatChoice, Form()] = "",
    weekdays: Annotated[list[Annotated[int, Field(ge=0, le=6)]] | None, Form()] = None,
    repeat_until: Annotated[str, Form()] = "",
) -> EventForm:
    return EventForm(
        title,
        first_day,
        last_day,
        is_all_day,
        start_time,
        end_time,
        repeat,
        weekdays or [],
        repeat_until,
    )


SubmittedEvent = Annotated[EventForm, Depends(_read_event_form)]


class EventFormError(ValueError):
    """Các ô chưa hợp lệ của form sự kiện, kèm thông báo cho từng ô."""

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("Form sự kiện có ô chưa hợp lệ")
        self.errors = errors


def _field_errors(
    error: EventFormError | event_service.EmptyRecurrenceError,
) -> dict[str, str]:
    return error.errors if isinstance(error, EventFormError) else {"repeat_until": str(error)}


def _read_day(text: str, name: str, errors: dict[str, str]) -> date | None:
    try:
        day = parse_date(text)
    except ValueError:
        errors[name] = "Ngày chưa đúng. Viết theo kiểu 22/12/2026."
        return None
    if not 2000 <= day.year < 2100:
        errors[name] = "Lịch chỉ nhận ngày từ năm 2000 đến 2099."
        return None
    return day


def _read_time(text: str, name: str, errors: dict[str, str]) -> time | None:
    try:
        return parse_time(text)
    except ValueError:
        errors[name] = "Giờ chưa đúng. Viết theo kiểu 8:30 hoặc 14:00."
        return None


def _draft_from_form(form: EventForm) -> EventDraft:
    """Để trống ngày kết thúc là trong cùng ngày; để trống giờ kết thúc là kéo dài một tiếng."""
    errors: dict[str, str] = {}
    if not form.title.strip():
        errors["title"] = "Bạn chưa viết tên sự kiện."
    elif len(form.title.strip()) > 200:
        errors["title"] = "Tên sự kiện tối đa 200 ký tự."
    first_day = _read_day(form.first_day, "first_day", errors)
    last_day = _read_day(form.last_day, "last_day", errors) if form.last_day.strip() else first_day
    start_time = end_time = None
    if not form.is_all_day:
        if form.start_time.strip():
            start_time = _read_time(form.start_time, "start_time", errors)
        else:
            errors["start_time"] = "Bạn chưa nhập giờ, hoặc chọn Cả ngày."
        if form.end_time.strip():
            end_time = _read_time(form.end_time, "end_time", errors)
        elif form.last_day.strip():
            errors["end_time"] = "Sự kiện nhiều ngày cần giờ kết thúc."
    until = None
    if form.repeat and form.repeat_until.strip():
        until = _read_day(form.repeat_until, "repeat_until", errors)
    if errors or first_day is None or last_day is None:
        raise EventFormError(errors)
    if start_time and not end_time:
        end = datetime.combine(first_day, start_time) + timedelta(hours=1)
        last_day, end_time = end.date(), end.time()
    if last_day < first_day:
        raise EventFormError({"last_day": "Ngày kết thúc phải từ ngày bắt đầu trở đi."})
    if start_time and end_time and (last_day, end_time) <= (first_day, start_time):
        raise EventFormError(
            {"end_time": "Phải sau giờ bắt đầu. Qua nửa đêm thì điền thêm Đến ngày."}
        )
    if form.repeat and (last_day - first_day).days > 31:
        raise EventFormError({"last_day": "Sự kiện lặp lại kéo dài tối đa 31 ngày mỗi lần."})
    return EventDraft(
        title=form.title,
        first_day=first_day,
        last_day=last_day,
        start_time=start_time,
        end_time=end_time,
        recurrence=Recurrence(frequency=form.repeat, weekdays=form.weekdays, until=until)
        if form.repeat
        else None,
    )


def _form_from_occurrence(occurrence: event_service.EventOccurrence) -> EventForm:
    ends_on = occurrence.ends_at.date() if occurrence.ends_at else occurrence.last_day
    return EventForm(
        title=occurrence.title,
        first_day=format_date(occurrence.first_day),
        last_day=format_date(ends_on) if ends_on != occurrence.first_day else "",
        is_all_day=occurrence.starts_at is None,
        start_time=f"{occurrence.starts_at:%H:%M}" if occurrence.starts_at else "",
        end_time=f"{occurrence.ends_at:%H:%M}" if occurrence.ends_at else "",
    )


def _form_from_event(event: ScheduleEvent, timezone: str) -> EventForm:
    form = _form_from_occurrence(event_service.as_occurrence(event, timezone))
    if event.recurrence_rule is None:
        return form
    rule = recurrence.read_rule(event.recurrence_rule)
    return replace(
        form,
        repeat=rule.frequency,
        weekdays=rule.weekdays,
        repeat_until=format_date(rule.until) if rule.until else "",
    )


def _calendar_page(
    request: Request,
    session: Session,
    user: User,
    day: date,
    form: EventForm | None = None,
    edited: ScheduleEvent | None = None,
    edited_date: date | None = None,
    errors: dict[str, str] | None = None,
) -> HTMLResponse:
    """`form` và `errors` thuộc về sự kiện `edited` đang sửa, hoặc về form thêm mới.

    Có `edited_date` là đang sửa riêng lần của ngày đó.
    """
    monday = day - timedelta(days=day.weekday())
    week = event_service.list_calendar_days(session, user, monday, 7)
    return templates.TemplateResponse(
        request,
        "schedule/calendar.html",
        {
            "today": logical_today_for(user),
            "week": week,
            "selected": week[day.weekday()],
            "previous_week": day - timedelta(days=7),
            "next_week": day + timedelta(days=7),
            "form": form or EventForm(first_day=format_date(day)),
            "edited": edited,
            "edited_date": edited_date,
            "errors": errors or {},
        },
        status_code=400 if errors else 200,
        # Địa chỉ của trang vẫn là lịch, không đổi thành địa chỉ nhận form
        headers={"HX-Push-Url": "false"} if errors else None,
    )


def _get_event_or_404(session: Session, user_id: int, event_id: int) -> ScheduleEvent:
    try:
        return event_service.get_event(session, user_id, event_id)
    except event_service.EventNotFoundError as error:
        raise HTTPException(status_code=404) from error


def _get_occurrence_or_404(
    session: Session, user: User, event_id: int, original_date: date
) -> event_service.EventOccurrence:
    try:
        return event_service.get_occurrence(session, user, event_id, original_date)
    except event_service.EventNotFoundError as error:
        raise HTTPException(status_code=404) from error


def _first_day_of(event: ScheduleEvent, user: User) -> date:
    return event_service.as_occurrence(event, user.timezone).first_day


def _shown_day(form: EventForm, user: User) -> date:
    """Ngày để hiện khi form thêm mới bị lỗi: ngày đang gõ, gõ sai ngày thì về hôm nay."""
    return _read_day(form.first_day, "first_day", {}) or logical_today_for(user)


def _back_to_day(day: date) -> RedirectResponse:
    return RedirectResponse(f"/schedule/calendar?day={day}", status_code=303)


@router.get("/calendar", response_class=HTMLResponse)
def calendar_page(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    day: date | None = None,
    edit: int | None = None,
    on: date | None = None,
) -> HTMLResponse:
    """Tuần chứa `day` và chi tiết ngày đó, mặc định hôm nay. `?edit=5` mở form sửa sự kiện 5
    hoặc cả chuỗi của nó, thêm `&on=2026-12-28` thì chỉ sửa riêng lần của ngày đó."""
    if day is not None and not 2000 <= day.year <= 2100:
        raise HTTPException(status_code=404, detail="Lịch chỉ có từ năm 2000 đến 2100.")
    if edit is None:
        return _calendar_page(request, session, user, day or logical_today_for(user))
    event = _get_event_or_404(session, user.id, edit)
    if on is None:
        form = _form_from_event(event, user.timezone)
        return _calendar_page(
            request, session, user, day or _first_day_of(event, user), form, event
        )
    occurrence = _get_occurrence_or_404(session, user, event.id, on)
    form = _form_from_occurrence(occurrence)
    return _calendar_page(
        request, session, user, day or occurrence.first_day, form, event, edited_date=on
    )


@router.post("/events")
def create_event(
    request: Request, user: CurrentUser, session: DatabaseSession, form: SubmittedEvent
) -> Response:
    try:
        event = event_service.create_event(session, user, _draft_from_form(form))
    except (EventFormError, event_service.EmptyRecurrenceError) as error:
        return _calendar_page(
            request, session, user, _shown_day(form, user), form, errors=_field_errors(error)
        )
    return _back_to_day(_first_day_of(event, user))


@router.post("/events/{event_id}/edit")
def update_event(
    request: Request,
    event_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    form: SubmittedEvent,
) -> Response:
    """Sửa sự kiện; sự kiện lặp thì sửa cả chuỗi."""
    event = _get_event_or_404(session, user.id, event_id)
    try:
        event = event_service.update_event(session, user, event.id, _draft_from_form(form))
    except (EventFormError, event_service.EmptyRecurrenceError) as error:
        day = _first_day_of(event, user)
        return _calendar_page(request, session, user, day, form, event, errors=_field_errors(error))
    return _back_to_day(_first_day_of(event, user))


@router.post("/events/{event_id}/delete")
def delete_event(event_id: int, user: CurrentUser, session: DatabaseSession) -> RedirectResponse:
    event = _get_event_or_404(session, user.id, event_id)
    day = _first_day_of(event, user)
    event_service.delete_event(session, user.id, event.id)
    return _back_to_day(day)


@router.post("/events/{event_id}/occurrences/{original_date}/edit")
def update_occurrence(
    request: Request,
    event_id: int,
    original_date: date,
    user: CurrentUser,
    session: DatabaseSession,
    form: SubmittedEvent,
) -> Response:
    """Sửa riêng một lần. Cách lặp là của cả chuỗi nên bỏ qua nếu có gửi kèm."""
    occurrence = _get_occurrence_or_404(session, user, event_id, original_date)
    form = replace(form, repeat="", weekdays=[], repeat_until="")
    try:
        occurrence = event_service.update_occurrence(
            session, user, event_id, original_date, _draft_from_form(form)
        )
    except EventFormError as error:
        event = _get_event_or_404(session, user.id, event_id)
        return _calendar_page(
            request,
            session,
            user,
            occurrence.first_day,
            form,
            event,
            original_date,
            error.errors,
        )
    return _back_to_day(occurrence.first_day)


@router.post("/events/{event_id}/occurrences/{original_date}/cancel")
def cancel_occurrence(
    event_id: int, original_date: date, user: CurrentUser, session: DatabaseSession
) -> RedirectResponse:
    occurrence = _get_occurrence_or_404(session, user, event_id, original_date)
    event_service.cancel_occurrence(session, user, event_id, original_date)
    return _back_to_day(occurrence.first_day)


@router.get("/partials/daily-events", response_class=HTMLResponse)
def daily_events(
    request: Request, date: date, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    """Mục trên trang tổng kết: sự kiện của một ngày, chỉ để xem."""
    if not has_day_started(user, date):
        raise HTTPException(status_code=404)
    return templates.TemplateResponse(
        request,
        "schedule/_daily_events.html",
        {
            "agenda": event_service.list_calendar_days(session, user, date, 1)[0],
            "today": logical_today_for(user),
        },
    )
