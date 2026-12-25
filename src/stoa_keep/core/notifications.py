"""Thông báo trong app: những gì mới mà một người chưa xem (ADR-0020).

Thông báo không được lưu riêng. Mỗi module tự tính từ dữ liệu của mình và đăng ký hàm tính trong
`main.py`, như thẻ trang chủ (`home_cards.py`). Xem xong tin hay xử lý xong góp ý thì thông báo tự
hết, nên số trên chuông không bao giờ lệch với dữ liệu thật.
"""

import secrets
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import event
from sqlmodel import Session

from stoa_keep.core.users import User


@dataclass(frozen=True)
class Notification:
    """`key` phân biệt các thông báo của một người, ví dụ `group-12`. `count` là số thứ chưa xem."""

    key: str
    title: str
    detail: str
    path: str
    count: int


NotificationSource = Callable[[Session, User], list[Notification]]
_notification_sources: list[NotificationSource] = []


def register_notification_source(source: NotificationSource) -> None:
    """Nguồn chạy mỗi lần mở trang và mỗi lần trình duyệt hỏi lại, nên chỉ được đọc rất ít dòng.

    Đăng ký trùng thì bỏ qua, vì test tạo app nhiều lần.
    """
    if source not in _notification_sources:
        _notification_sources.append(source)


def list_notifications(session: Session, user: User) -> list[Notification]:
    return [item for source in _notification_sources for item in source(session, user)]


class _ChangeMarker:
    """Mã đổi sau mỗi lần ghi database, trừ lần chỉ ghi ai đang hoạt động.

    Giữ trong bộ nhớ để đọc mà không đánh thức database.

    Mã ngẫu nhiên nên máy chủ khởi động lại thì mã cũng khác, và không lộ đã có bao nhiêu lần ghi.
    """

    def __init__(self) -> None:
        self.value = secrets.token_hex(8)

    def renew(self, session: Session) -> None:
        if session.info.pop("keeps_change_marker", False):  # xem `record_activity`
            return
        self.value = secrets.token_hex(8)


_change_marker = _ChangeMarker()
event.listen(Session, "after_commit", _change_marker.renew)


def current_change_marker() -> str:
    """Còn giống lần trước thì không ai có thông báo mới, khỏi phải tính lại (ADR-0035)."""
    return _change_marker.value
