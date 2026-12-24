"""Route của module suy ngẫm: chỉ đọc input, gọi service, chọn template.

Trang có JavaScript thì tự lưu qua `PUT /reflection/partials/editor`; không có thì bấm "Lưu" và form
gửi `POST` như thường.
"""

from datetime import date, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlmodel import Session

from stoa_keep.core.auth import CurrentUser, DatabaseSession
from stoa_keep.core.clock import as_utc, to_local
from stoa_keep.core.users import User, logical_today_for
from stoa_keep.modules.reflection import service
from stoa_keep.modules.reflection.models import ReflectionEntry
from stoa_keep.modules.reflection.schemas import EntryContent, EntryForm
from stoa_keep.modules.reflection.search import search_entries
from stoa_keep.modules.reflection.templating import templates

router = APIRouter(prefix="/reflection", tags=["reflection"])


def _status_context(
    user: User, day: date, entry: ReflectionEntry | None, latest: ReflectionEntry | None = None
) -> dict[str, Any]:
    """Biến cho `_save_status.html`. `latest` có giá trị khi bài đã được lưu ở nơi khác."""
    shown = latest or entry
    return {
        "day": day,
        "version": entry.version if entry else 0,
        "latest": latest,
        "saved_at": to_local(as_utc(shown.updated_at), user.timezone) if shown else None,
    }


def _ensure_day_is_available(user: User, day: date) -> None:
    try:
        service.ensure_day_is_available(user, day)
    except service.DayNotAvailableError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


def _entry_page(
    request: Request,
    session: Session,
    user: User,
    day: date,
    content: EntryContent | ReflectionEntry,
    status_context: dict[str, Any],
    status: int = 200,
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "reflection/index.html",
        {
            "today": logical_today_for(user),
            "previous_day": day - timedelta(days=1),
            "next_day": day + timedelta(days=1),
            "week": service.week_of(session, user.id, day),
            "past_entries": service.entries_in_past_years(session, user.id, day),
            "content": content,
            "user_id": user.id,
            **status_context,
        },
        status_code=status,
        # Bấm nút quay lại thì tải bản mới nhất, không hiện lại trang cũ trình duyệt đã giữ (REF-05)
        headers={"Cache-Control": "no-store"},
    )


@router.get("", response_class=HTMLResponse)
def today_page(request: Request, user: CurrentUser, session: DatabaseSession) -> HTMLResponse:
    return entry_page(request, logical_today_for(user), user, session)


@router.get("/calendar", response_class=HTMLResponse)
def calendar_page(
    request: Request, user: CurrentUser, session: DatabaseSession, date: date | None = None
) -> HTMLResponse:
    """Lịch của tháng chứa `date`, mặc định là tháng này, để tìm lại bài cũ (REF-04)."""
    today = logical_today_for(user)
    first_day = (date or today).replace(day=1)
    _ensure_day_is_available(user, first_day)
    return templates.TemplateResponse(
        request,
        "reflection/calendar.html",
        {
            "today": today,
            "first_day": first_day,
            "previous_month": first_day - timedelta(days=1),
            "next_month": first_day + timedelta(days=31),
            "month": service.month_of(session, user.id, first_day),
        },
    )


@router.get("/search", response_class=HTMLResponse)
def search_page(request: Request, user: CurrentUser) -> HTMLResponse:
    return templates.TemplateResponse(request, "reflection/search.html", {"query": ""})


@router.post("/search", response_class=HTMLResponse)
def search(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    query: Annotated[str, Form(max_length=100)] = "",
) -> HTMLResponse:
    """Tìm trong các bài cũ (REF-06). Dùng `POST` để chữ cần tìm không nằm trong đường dẫn, vì log
    của máy chủ ghi lại cả đường dẫn (NFR-05)."""
    return templates.TemplateResponse(
        request,
        "reflection/search.html",
        {"query": query.strip(), "results": search_entries(session, user.id, query)},
    )


@router.get("/{day}", response_class=HTMLResponse)
def entry_page(
    request: Request, day: date, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    _ensure_day_is_available(user, day)
    entry = service.get_entry(session, user.id, day)
    return _entry_page(
        request, session, user, day, entry or EntryContent(), _status_context(user, day, entry)
    )


def _save(session: Session, user: User, day: date, form: EntryForm) -> ReflectionEntry:
    _ensure_day_is_available(user, day)
    version = form.version if form.replaces_version is None else form.replaces_version
    return service.save_entry(session, user, day, form, version)


@router.post("/{day}")
def save_entry(
    request: Request,
    day: date,
    user: CurrentUser,
    session: DatabaseSession,
    form: Annotated[EntryForm, Form()],
) -> Response:
    try:
        _save(session, user, day, form)
    except service.EntryConflictError as error:
        context = _status_context(user, day, None, error.latest)
        context["version"] = form.version
        return _entry_page(request, session, user, day, form, context, status=409)
    return RedirectResponse(f"/reflection/{day}", status_code=303)


@router.get("/partials/editor", response_class=HTMLResponse)
def entry_editor(
    request: Request, date: date, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    """Form viết của một ngày, là mục suy ngẫm trên trang tổng kết."""
    _ensure_day_is_available(user, date)
    entry = service.get_entry(session, user.id, date)
    return templates.TemplateResponse(
        request,
        "reflection/_editor.html",
        {
            "content": entry or EntryContent(),
            "user_id": user.id,
            **_status_context(user, date, entry),
        },
    )


@router.put("/partials/editor", response_class=HTMLResponse)
def autosave_entry(
    request: Request,
    date: date,
    user: CurrentUser,
    session: DatabaseSession,
    form: Annotated[EntryForm, Form()],
    shows_week: bool = False,
) -> HTMLResponse:
    """Tự lưu khi đang gõ. Chỉ trả phần trạng thái, không đụng vào các ô đang viết.

    `shows_week`: trang đang mở có hiên bảy ngọn đèn nên cần kèm bản mới của nó.
    """
    try:
        entry = _save(session, user, date, form)
    except service.EntryConflictError as error:
        context = _status_context(user, date, None, error.latest)
        # Giữ số bản cũ: chưa chọn bản nào thì các lần tự lưu sau vẫn không ghi đè
        context["version"] = form.version
        return templates.TemplateResponse(
            request, "reflection/_save_status.html", context, status_code=409
        )
    return templates.TemplateResponse(
        request,
        "reflection/_saved.html",
        {
            **_status_context(user, date, entry),
            "today": logical_today_for(user),
            "week": service.week_of(session, user.id, date) if shows_week else None,
        },
    )
