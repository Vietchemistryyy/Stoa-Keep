"""Soạn thông báo đẩy cho một tin vừa gửi, và chọn người nhận."""

from sqlmodel import Session, select

from stoa_keep.core.push import PushMessage
from stoa_keep.core.users import User
from stoa_keep.modules.groups.models import GroupMembership, GroupMessage, UserGroup


def new_message_push(
    session: Session, sender: User, message: GroupMessage
) -> tuple[list[int], PushMessage]:
    """Người nhận là mọi thành viên khác. Chat riêng lấy tên người gửi làm tiêu đề."""
    group = session.get_one(UserGroup, message.group_id)
    recipient_ids = session.exec(
        select(GroupMembership.user_id).where(
            GroupMembership.group_id == group.id, GroupMembership.user_id != sender.id
        )
    ).all()
    text = " ".join(message.body.split()) or "Đã gửi một ảnh"
    preview = text if len(text) <= 140 else f"{text[:139]}…"
    is_direct = group.direct_key is not None
    return list(recipient_ids), PushMessage(
        key=f"group-{group.id}",
        title=sender.shown_name if is_direct else group.name,
        body=preview if is_direct else f"{sender.shown_name}: {preview}",
        path=f"/groups/{group.id}",
    )
