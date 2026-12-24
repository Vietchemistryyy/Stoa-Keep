"""Bảng của module lịch trình. Chỉ code trong `modules/schedule/` được đọc, ghi bảng này."""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, Text, text
from sqlmodel import Field

from stoa_keep.core.db import TimestampedModel, id_field, user_id_field


class ScheduleTask(TimestampedModel, table=True):
    """Một việc cần làm. `due_on` là hạn chót, `planned_for` là ngày định làm: hai chuyện khác nhau.

    Việc đã bỏ (`cancelled`) vẫn còn trong bảng để làm lại được, tới khi người dùng xóa hẳn.
    """

    __tablename__ = "schedule_task"
    __table_args__ = (
        CheckConstraint("status IN ('todo', 'done', 'cancelled')", name="schedule_task_status"),
        CheckConstraint(
            "(status = 'done') = (completed_at IS NOT NULL)", name="schedule_task_completed_at"
        ),
        Index("schedule_task_user_id_planned_for_idx", "user_id", "planned_for"),
        Index(
            "schedule_task_user_id_due_on_idx",
            "user_id",
            "due_on",
            postgresql_where=text("status = 'todo'"),
            sqlite_where=text("status = 'todo'"),
        ),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    title: str = Field(max_length=200, nullable=False)
    note: str | None = Field(default=None, sa_type=Text)
    status: str = Field(default="todo", nullable=False, sa_type=String(10))
    due_on: date | None = Field(default=None)
    planned_for: date | None = Field(default=None)
    completed_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class ScheduleEvent(TimestampedModel, table=True):
    """Một sự kiện: có giờ (`starts_at`, `ends_at`) hoặc cả ngày (`start_date`, `end_date`).

    Cả ngày lưu bằng `date`, không lưu nửa đêm UTC (ADR-0006); `end_date` tính cả ngày đó.
    `timezone` là múi giờ lúc ghi, cần để tính sự kiện lặp theo giờ địa phương (ADR-0008).
    """

    __tablename__ = "schedule_event"
    __table_args__ = (
        CheckConstraint(
            "(starts_at IS NOT NULL AND ends_at IS NOT NULL"
            " AND start_date IS NULL AND end_date IS NULL)"
            " OR (starts_at IS NULL AND ends_at IS NULL"
            " AND start_date IS NOT NULL AND end_date IS NOT NULL)",
            name="schedule_event_timed_or_all_day",
        ),
        CheckConstraint("ends_at > starts_at", name="schedule_event_ends_after_start"),
        CheckConstraint("end_date >= start_date", name="schedule_event_end_date_after_start"),
        Index("schedule_event_user_id_starts_at_idx", "user_id", "starts_at"),
        Index("schedule_event_user_id_start_date_idx", "user_id", "start_date"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    title: str = Field(max_length=200, nullable=False)
    starts_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    ends_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    start_date: date | None = Field(default=None)
    end_date: date | None = Field(default=None)
    timezone: str = Field(nullable=False)
