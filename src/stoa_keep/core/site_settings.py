"""Cài đặt của cả hệ thống mà admin đổi được trên web, lưu trong database.

Bảng có tối đa một dòng. Chưa có dòng nào nghĩa là admin chưa chọn, app theo cấu hình máy chủ.
"""

from sqlalchemy import CheckConstraint
from sqlmodel import Field, Session

from stoa_keep.core.config import get_settings
from stoa_keep.core.db import TimestampedModel


class SiteSettings(TimestampedModel, table=True):
    __tablename__ = "site_settings"
    __table_args__ = (CheckConstraint("id = 1", name="site_settings_single_row"),)

    id: int = Field(default=1, primary_key=True, sa_column_kwargs={"autoincrement": False})
    allows_signup: bool = Field(nullable=False)


def is_signup_allowed(session: Session) -> bool:
    """Lựa chọn của admin trên web; chưa chọn thì theo `STOA_SIGNUP_ENABLED` (production: tắt)."""
    site_settings = session.get(SiteSettings, 1)
    return get_settings().allows_signup if site_settings is None else site_settings.allows_signup
