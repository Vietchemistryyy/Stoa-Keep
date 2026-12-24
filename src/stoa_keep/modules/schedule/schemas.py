"""Dữ liệu vào của module lịch trình."""

from datetime import date, time
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

TaskStatus = Literal["todo", "done", "cancelled"]


class TaskDraft(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    due_on: date | None = None
    planned_for: date | None = None


class Recurrence(BaseModel):
    """Cách một sự kiện lặp lại. `weekdays` chỉ dùng cho hằng tuần, thứ Hai là 0; `until` là ngày
    cuối cùng còn được lặp, trống là lặp mãi."""

    frequency: Literal["daily", "weekly", "monthly"]
    weekdays: list[Annotated[int, Field(ge=0, le=6)]] = []
    until: date | None = Field(default=None, le=date(2100, 12, 31))


class EventDraft(BaseModel):
    """Sự kiện như người dùng nghĩ: ngày và giờ địa phương. Không có giờ là sự kiện cả ngày.

    `last_day` tính cả ngày đó. Năm bị giới hạn để một ngày gõ nhầm không thành sự kiện ở
    năm 2 hay 9999.
    """

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    first_day: date = Field(ge=date(2000, 1, 1), le=date(2100, 12, 31))
    last_day: date = Field(ge=date(2000, 1, 1), le=date(2100, 12, 31))
    start_time: time | None = None
    end_time: time | None = None
    recurrence: Recurrence | None = None

    @model_validator(mode="after")
    def check_end_is_after_start(self) -> Self:
        if (self.start_time is None) != (self.end_time is None):
            raise ValueError("Giờ bắt đầu và giờ kết thúc phải cùng có hoặc cùng trống")
        if self.last_day < self.first_day:
            raise ValueError("Ngày kết thúc phải từ ngày bắt đầu trở đi")
        if (
            self.start_time is not None
            and self.end_time is not None
            and (self.last_day, self.end_time) <= (self.first_day, self.start_time)
        ):
            raise ValueError("Giờ kết thúc phải sau giờ bắt đầu")
        if self.recurrence and (self.last_day - self.first_day).days > 31:
            raise ValueError("Mỗi lần của sự kiện lặp lại kéo dài tối đa 31 ngày")
        return self
