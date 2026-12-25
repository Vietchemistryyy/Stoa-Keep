"""Tìm lại tin nhắn và ảnh cũ trong một cuộc trò chuyện."""

from dataclasses import dataclass

from sqlmodel import Session, col, select

from stoa_keep.core.people import without_accents
from stoa_keep.modules.groups import service
from stoa_keep.modules.groups.models import GroupImage, GroupMessage


@dataclass(frozen=True)
class HistoryPage:
    messages: list[service.MessageView]  # mới nhất trước
    next_before: int | None  # xem tiếp từ tin cũ hơn id này; None là đã hết


def search_messages(
    session: Session, user_id: int, group_id: int, query: str, before_id: int | None = None
) -> HistoryPage:
    """Tối đa 30 tin có chứa `query`, không phân biệt hoa thường và dấu.

    Nội dung được mã hóa trong database (ADR-0031) nên phải giải mã rồi so trong Python. Mỗi lần đọc
    tối đa 5.000 tin để trang không chờ lâu; còn tin cũ hơn thì người dùng bấm tìm tiếp.
    """
    service.get_group(session, user_id, group_id)
    wanted = without_accents(" ".join(query.split()))
    if len(wanted) < 2:
        return HistoryPage([], None)
    messages = select(GroupMessage.id, GroupMessage.body).where(
        GroupMessage.group_id == group_id,
        col(GroupMessage.deleted_at).is_(None),
        col(GroupMessage.activity).is_(None),
        service.is_shared_with(user_id, group_id),
    )
    if before_id:
        messages = messages.where(col(GroupMessage.id) < before_id)
    rows = session.exec(messages.order_by(col(GroupMessage.id).desc()).limit(5000)).all()
    found_ids = [
        message_id for message_id, body in rows if wanted in without_accents(" ".join(body.split()))
    ]
    next_before = rows[-1][0] if len(rows) == 5000 else None
    if len(found_ids) > 30:
        found_ids = found_ids[:30]
        next_before = found_ids[-1]
    return HistoryPage(
        service.list_message_views(session, user_id, group_id, found_ids), next_before
    )


def list_photos(
    session: Session, user_id: int, group_id: int, before_id: int | None = None
) -> HistoryPage:
    """Các tin có ảnh hoặc GIF, mỗi trang 30 tin. Nội dung ảnh để trình duyệt tải riêng."""
    service.get_group(session, user_id, group_id)
    messages = (
        select(GroupMessage.id)
        .join(GroupImage, col(GroupImage.message_id) == col(GroupMessage.id))
        .where(GroupMessage.group_id == group_id, service.is_shared_with(user_id, group_id))
    )
    if before_id:
        messages = messages.where(col(GroupMessage.id) < before_id)
    found_ids = session.exec(messages.order_by(col(GroupMessage.id).desc()).limit(31)).all()
    return HistoryPage(
        service.list_message_views(session, user_id, group_id, list(found_ids[:30])),
        next_before=found_ids[29] if len(found_ids) > 30 else None,
    )
