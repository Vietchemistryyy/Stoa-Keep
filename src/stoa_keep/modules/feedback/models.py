"""Bảng của module góp ý. Chỉ code trong `modules/feedback/` được đọc, ghi bảng này."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, Text, false
from sqlmodel import Field

from stoa_keep.core.db import TimestampedModel, id_field, user_id_field


class FeedbackMessage(TimestampedModel, table=True):
    """Một góp ý. `handled_at` trống nghĩa là admin chưa xử lý."""

    __tablename__ = "feedback_message"
    __table_args__ = (
        CheckConstraint("kind IN ('idea', 'problem', 'other')", name="feedback_message_kind_known"),
        Index("feedback_message_user_id_created_at_idx", "user_id", "created_at"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    kind: str = Field(nullable=False, sa_type=String(10))
    content: str = Field(nullable=False, sa_type=Text)
    handled_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    # Admin đã xử lý mà người gửi chưa mở lại trang góp ý
    has_unseen_result: bool = Field(
        default=False, nullable=False, sa_column_kwargs={"server_default": false()}
    )
