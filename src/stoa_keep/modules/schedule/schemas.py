"""Dữ liệu vào của module lịch trình."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

TaskStatus = Literal["todo", "done", "cancelled"]


class TaskDraft(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    due_on: date | None = None
    planned_for: date | None = None
