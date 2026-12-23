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
