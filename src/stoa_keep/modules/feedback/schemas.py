"""Dữ liệu vào của module góp ý."""

from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

FeedbackKind = Literal["idea", "problem", "other"]


class FeedbackDraft(BaseModel):
    kind: FeedbackKind
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
