"""Bảng của module suy ngẫm. Chỉ code trong `modules/reflection/` được đọc, ghi bảng này."""

from datetime import date

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlmodel import Field

from stoa_keep.core.db import TimestampedModel, id_field, user_id_field
from stoa_keep.core.encryption import EncryptedSmallInteger, EncryptedText


class ReflectionEntry(TimestampedModel, table=True):
    """Bài suy ngẫm của một ngày logic. Ràng buộc UNIQUE bảo đảm mỗi ngày chỉ có một bài.

    `version` tăng sau mỗi lần lưu, để phát hiện thiết bị khác đã lưu bản mới hơn
    (system design 5.7).
    """

    __tablename__ = "reflection_entry"
    __table_args__ = (
        UniqueConstraint("user_id", "entry_date", name="reflection_entry_user_id_entry_date_key"),
        CheckConstraint("mood BETWEEN 1 AND 5", name="reflection_entry_mood_range"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    entry_date: date = Field(nullable=False)
    did_well: str = Field(default="", nullable=False, sa_type=EncryptedText)
    could_improve: str = Field(default="", nullable=False, sa_type=EncryptedText)
    do_differently: str = Field(default="", nullable=False, sa_type=EncryptedText)
    free_text: str = Field(default="", nullable=False, sa_type=EncryptedText)
    mood: int | None = Field(default=None, sa_type=EncryptedSmallInteger)
    version: int = Field(default=1, nullable=False)

    @property
    def is_blank(self) -> bool:
        """Đã mở ra viết rồi xóa hết thì coi như ngày đó chưa viết gì."""
        texts = (self.did_well, self.could_improve, self.do_differently, self.free_text)
        return self.mood is None and not any(text.strip() for text in texts)
