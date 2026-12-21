"""Dữ liệu vào của module chi tiêu, kiểm tra bằng Pydantic trước khi tới service."""

from typing import Annotated

from pydantic import BaseModel, StringConstraints

CategoryName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


class CategoryInput(BaseModel):
    name: CategoryName


NOTE_MAX_LENGTH = 500
