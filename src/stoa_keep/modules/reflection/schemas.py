"""Dữ liệu vào của module suy ngẫm, kiểm tra bằng Pydantic trước khi tới service."""

from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field


def _use_single_line_breaks(text: str) -> str:
    """Form gửi xuống dòng thành hai ký tự, còn `maxlength` của ô nhập chỉ đếm một."""
    return text.replace("\r\n", "\n")


EntryText = Annotated[str, BeforeValidator(_use_single_line_breaks), Field(max_length=10_000)]


class EntryContent(BaseModel):
    did_well: EntryText = ""
    could_improve: EntryText = ""
    do_differently: EntryText = ""
    free_text: EntryText = ""
    mood: Annotated[int | None, BeforeValidator(lambda value: value or None), Field(ge=1, le=5)] = (
        None
    )


class EntryForm(EntryContent):
    """`version` là bản mà người viết đang thấy, 0 khi ngày đó chưa có bài.

    `replaces_version` chỉ có khi người viết đã xem bản lưu ở thiết bị khác và chọn ghi đè nó.
    """

    version: int = 0
    replaces_version: int | None = None
