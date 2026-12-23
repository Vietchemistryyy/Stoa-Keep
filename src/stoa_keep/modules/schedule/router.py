"""Route của module lịch trình: chỉ đọc input, gọi service, chọn template.

Mọi thao tác là form thường gửi POST rồi chuyển về trang danh sách. `hx-boost` trong template cho
HTMX gửi chính các form đó và chỉ thay phần danh sách, nên không cần route riêng cho HTMX.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlmodel import Session

from stoa_keep.core.auth import CurrentUser, DatabaseSession
from stoa_keep.core.users import User, has_day_started, logical_today_for
from stoa_keep.core.vietnamese_dates import format_date, parse_date
from stoa_keep.modules.schedule import service
from stoa_keep.modules.schedule.models import ScheduleTask
from stoa_keep.modules.schedule.schemas import TaskDraft, TaskStatus
from stoa_keep.modules.schedule.templating import templates

router = APIRouter(prefix="/schedule", tags=["schedule"])


@dataclass(frozen=True)
class TaskForm:
    """Nội dung form đúng như người dùng gõ, để hiện lại khi có ô chưa hợp lệ."""

    title: str = ""
    note: str = ""
    due_on: str = ""
    planned_for: str = ""


class TaskFormError(ValueError):
    """Các ô chưa hợp lệ của form việc cần làm, kèm thông báo cho từng ô."""

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("Form việc cần làm có ô chưa hợp lệ")
        self.errors = errors


def _draft_from_form(form: TaskForm) -> TaskDraft:
    errors = {}
    if not form.title.strip():
        errors["title"] = "Bạn chưa viết việc cần làm."
    elif len(form.title.strip()) > 200:
        errors["title"] = "Tên việc tối đa 200 ký tự."
    if len(form.note.strip()) > 500:
        errors["note"] = "Ghi chú tối đa 500 ký tự."
    days: dict[str, date | None] = {}
    for name, text in (("due_on", form.due_on), ("planned_for", form.planned_for)):
        try:
            days[name] = parse_date(text) if text.strip() else None
        except ValueError:
            errors[name] = "Ngày chưa đúng. Viết theo kiểu 22/12/2026."
    if errors:
        raise TaskFormError(errors)
    return TaskDraft(
        title=form.title, note=form.note, due_on=days["due_on"], planned_for=days["planned_for"]
    )


def _form_from_task(task: ScheduleTask) -> TaskForm:
    return TaskForm(
        title=task.title,
        note=task.note or "",
        due_on=format_date(task.due_on) if task.due_on else "",
        planned_for=format_date(task.planned_for) if task.planned_for else "",
    )


def _tasks_page(
    request: Request,
    session: Session,
    user: User,
    form: TaskForm | None = None,
    edited_id: int | None = None,
    errors: dict[str, str] | None = None,
) -> HTMLResponse:
    """`form` và `errors` thuộc về việc `edited_id` đang sửa, hoặc về form thêm mới."""
    today = logical_today_for(user)
    new_task_form = TaskForm(planned_for=format_date(today))
    return templates.TemplateResponse(
        request,
        "schedule/tasks.html",
        {
            "today": today,
            "tomorrow": today + timedelta(days=1),
            "board": service.task_board(session, user),
            "form": form if form and edited_id is None else new_task_form,
            "edit_form": form if edited_id is not None else None,
            "edited_id": edited_id,
            "errors": errors or {},
        },
        status_code=400 if errors else 200,
    )


def _get_task_or_404(session: Session, user_id: int, task_id: int) -> ScheduleTask:
    try:
        return service.get_task(session, user_id, task_id)
    except service.TaskNotFoundError as error:
        raise HTTPException(status_code=404) from error


def _back_to_tasks() -> RedirectResponse:
    return RedirectResponse("/schedule/tasks", status_code=303)


@router.get("/tasks", response_class=HTMLResponse)
def tasks_page(
    request: Request, user: CurrentUser, session: DatabaseSession, edit: int | None = None
) -> HTMLResponse:
    """Mọi việc đang có. `?edit=5` mở form sửa ngay tại dòng của việc số 5."""
    if edit is None:
        return _tasks_page(request, session, user)
    task = _get_task_or_404(session, user.id, edit)
    return _tasks_page(request, session, user, _form_from_task(task), task.id)


@router.post("/tasks")
def create_task(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    title: Annotated[str, Form()] = "",
    note: Annotated[str, Form()] = "",
    due_on: Annotated[str, Form()] = "",
    planned_for: Annotated[str, Form()] = "",
) -> Response:
    form = TaskForm(title, note, due_on, planned_for)
    try:
        service.create_task(session, user.id, _draft_from_form(form))
    except TaskFormError as error:
        return _tasks_page(request, session, user, form, errors=error.errors)
    return _back_to_tasks()


@router.post("/tasks/{task_id}/edit")
def update_task(
    request: Request,
    task_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    title: Annotated[str, Form()] = "",
    note: Annotated[str, Form()] = "",
    due_on: Annotated[str, Form()] = "",
    planned_for: Annotated[str, Form()] = "",
) -> Response:
    task = _get_task_or_404(session, user.id, task_id)
    form = TaskForm(title, note, due_on, planned_for)
    try:
        service.update_task(session, user.id, task.id, _draft_from_form(form))
    except TaskFormError as error:
        return _tasks_page(request, session, user, form, task.id, error.errors)
    return _back_to_tasks()


@router.post("/tasks/{task_id}/status")
def set_task_status(
    task_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    status: Annotated[TaskStatus, Form()] = "done",
) -> RedirectResponse:
    task = _get_task_or_404(session, user.id, task_id)
    service.set_task_status(session, user.id, task.id, status)
    return _back_to_tasks()


@router.post("/tasks/{task_id}/plan")
def plan_task(
    task_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    planned_for: Annotated[date | None, Form()] = None,
) -> RedirectResponse:
    """Chuyển việc sang ngày khác bằng một nút bấm; để trống là chưa xếp ngày."""
    task = _get_task_or_404(session, user.id, task_id)
    service.plan_task(session, user.id, task.id, planned_for)
    return _back_to_tasks()


@router.post("/tasks/{task_id}/delete")
def delete_task(task_id: int, user: CurrentUser, session: DatabaseSession) -> RedirectResponse:
    task = _get_task_or_404(session, user.id, task_id)
    service.delete_task(session, user.id, task.id)
    return _back_to_tasks()


# ---------- Các mục trên trang tổng kết cuối ngày ----------


@router.get("/partials/daily-summary", response_class=HTMLResponse)
def daily_summary(
    request: Request, date: date, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    """Hiên đèn của một ngày: việc đã xong và chưa xong. Chỉ hôm nay mới thắp đèn được."""
    if not has_day_started(user, date):
        raise HTTPException(status_code=404)
    day_tasks = service.day_tasks(session, user, date)
    return templates.TemplateResponse(
        request,
        "schedule/_daily_summary.html",
        {
            "day": date,
            "today": logical_today_for(user),
            "tasks": day_tasks.open + day_tasks.done,
            "done_count": len(day_tasks.done),
        },
    )


def _plan_tomorrow(
    request: Request, session: Session, user: User, title: str = "", error: str | None = None
) -> HTMLResponse:
    today = logical_today_for(user)
    board = service.task_board(session, user)
    return templates.TemplateResponse(
        request,
        "schedule/_plan_tomorrow.html",
        {
            "today": today,
            "tomorrow": today + timedelta(days=1),
            "chosen": board.tomorrow,
            "candidates": service.tomorrow_candidates(board),
            "title": title,
            "error": error,
        },
        status_code=400 if error else 200,
    )


@router.get("/partials/plan-tomorrow", response_class=HTMLResponse)
def plan_tomorrow(request: Request, user: CurrentUser, session: DatabaseSession) -> HTMLResponse:
    """Việc đã chọn cho ngày mai và những việc còn có thể chọn."""
    return _plan_tomorrow(request, session, user)


@router.post("/partials/plan-tomorrow", response_class=HTMLResponse)
def add_task_for_tomorrow(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    title: Annotated[str, Form()] = "",
) -> HTMLResponse:
    tomorrow = logical_today_for(user) + timedelta(days=1)
    form = TaskForm(title=title, planned_for=format_date(tomorrow))
    try:
        service.create_task(session, user.id, _draft_from_form(form))
    except TaskFormError as error:
        return _plan_tomorrow(request, session, user, title, error.errors["title"])
    return _plan_tomorrow(request, session, user)
