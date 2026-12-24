"""Việc cần làm và sự kiện trong file xuất dữ liệu (CORE-04), đăng ký trong main.py."""

from collections.abc import Iterator

from sqlmodel import Session, col, select

from stoa_keep.core.data_export import ExportRow, ExportTable
from stoa_keep.core.users import User
from stoa_keep.modules.schedule.models import ScheduleEvent, ScheduleEventException, ScheduleTask


def _task_rows(session: Session, user: User) -> Iterator[ExportRow]:
    tasks = session.exec(
        select(ScheduleTask)
        .where(ScheduleTask.user_id == user.id)
        .order_by(col(ScheduleTask.id))
        .execution_options(yield_per=500)
    )
    for task in tasks:
        yield (
            task.title,
            task.note,
            task.status,
            task.due_on,
            task.planned_for,
            task.completed_at,
            task.created_at,
        )


def _event_rows(session: Session, user: User) -> Iterator[ExportRow]:
    events = session.exec(
        select(ScheduleEvent)
        .where(ScheduleEvent.user_id == user.id)
        .order_by(col(ScheduleEvent.id))
        .execution_options(yield_per=500)
    )
    for event in events:
        yield (
            event.id,
            event.title,
            event.starts_at,
            event.ends_at,
            event.start_date,
            event.end_date,
            event.timezone,
            event.recurrence_rule,
            event.recurrence_ends_on,
        )


def _event_exception_rows(session: Session, user: User) -> Iterator[ExportRow]:
    exceptions = session.exec(
        select(ScheduleEventException)
        .join(ScheduleEvent, col(ScheduleEvent.id) == col(ScheduleEventException.event_id))
        .where(ScheduleEvent.user_id == user.id)
        .order_by(col(ScheduleEventException.event_id), col(ScheduleEventException.original_date))
        .execution_options(yield_per=500)
    )
    for exception in exceptions:
        yield (
            exception.event_id,
            exception.original_date,
            exception.is_cancelled,
            exception.title,
            exception.starts_at,
            exception.ends_at,
            exception.start_date,
            exception.end_date,
        )


EXPORT_TABLES = (
    ExportTable(
        name="tasks",
        csv_name="viec-can-lam",
        columns={
            "title": "Việc",
            "note": "Ghi chú",
            "status": "Trạng thái (todo: cần làm, done: xong, cancelled: bỏ)",
            "due_on": "Hạn chót",
            "planned_for": "Ngày định làm",
            "completed_at": "Xong lúc",
            "created_at": "Ghi lúc",
        },
        rows=_task_rows,
    ),
    ExportTable(
        name="events",
        csv_name="su-kien",
        columns={
            "event_id": "Mã sự kiện",
            "title": "Sự kiện",
            "starts_at": "Bắt đầu",
            "ends_at": "Kết thúc",
            "start_date": "Cả ngày, từ ngày",
            "end_date": "Cả ngày, đến hết ngày",
            "timezone": "Múi giờ của sự kiện",
            "recurrence_rule": "Quy tắc lặp (RRULE)",
            "recurrence_ends_on": "Lặp tới ngày",
        },
        rows=_event_rows,
    ),
    ExportTable(
        name="event_changes",
        csv_name="su-kien-doi-rieng-mot-lan",
        columns={
            "event_id": "Mã sự kiện",
            "original_date": "Ngày của lần lặp",
            "is_cancelled": "Đã bỏ",
            "title": "Tên mới",
            "starts_at": "Bắt đầu",
            "ends_at": "Kết thúc",
            "start_date": "Cả ngày, từ ngày",
            "end_date": "Cả ngày, đến hết ngày",
        },
        rows=_event_exception_rows,
    ),
)
