"""Ai đã xem tới tin nào trong một cuộc trò chuyện (ADR-0039).

Tính từ vị trí đọc có sẵn ở `group_membership`, nên chỉ biết mỗi người đã đọc tới đâu, không biết
lúc nào.
"""

from collections import defaultdict

from sqlalchemy.orm import aliased
from sqlmodel import Session, and_, col, func, select

from stoa_keep.core.users import User
from stoa_keep.modules.groups.conversations import Face
from stoa_keep.modules.groups.models import GroupMembership, GroupMessage


def list_seen_by(session: Session, user_id: int, group_id: int) -> dict[int, list[Face]]:
    """Theo id tin: những người khác có tin đó là tin cuối họ đã xem, người vào sớm đứng trước.

    Không tính dòng báo, tin mà một trong hai bên không được chia sẻ, và tin của chính người đó.
    Người được thêm vào nhóm mà chưa mở lần nào thì vị trí đọc có sẵn chưa nói lên điều gì, nên
    cũng bỏ qua.
    """
    viewer = aliased(GroupMembership)
    seen_message = aliased(GroupMessage)
    last_seen_id = (
        select(GroupMessage.id)
        .where(
            GroupMessage.group_id == group_id,
            col(GroupMessage.deleted_at).is_(None),
            col(GroupMessage.activity).is_(None),
            col(GroupMessage.created_revision) <= col(GroupMembership.last_read_revision),
            col(GroupMessage.created_revision) > col(GroupMembership.hidden_up_to_revision),
            col(GroupMessage.created_revision) > col(viewer.hidden_up_to_revision),
        )
        .order_by(col(GroupMessage.id).desc())
        .limit(1)
        .correlate(GroupMembership, viewer)
        .scalar_subquery()
    )
    rows = session.exec(
        select(seen_message.id, User)
        .select_from(GroupMembership)
        .join(User, col(User.id) == col(GroupMembership.user_id))
        .join(viewer, and_(col(viewer.group_id) == group_id, col(viewer.user_id) == user_id))
        .join(
            seen_message,
            and_(
                col(seen_message.id) == last_seen_id,
                col(seen_message.user_id) != col(GroupMembership.user_id),
            ),
        )
        .where(
            GroupMembership.group_id == group_id,
            GroupMembership.user_id != user_id,
            col(GroupMembership.last_opened_at).is_not(None),
        )
        .order_by(col(GroupMembership.id))
    ).all()
    seen_by: defaultdict[int, list[Face]] = defaultdict(list)
    for message_id, person in rows:
        seen_by[message_id].append(Face(person.id, person.shown_name, person.avatar_version))
    return dict(seen_by)


def seen_progress(session: Session, user_id: int, group_id: int) -> int:
    """Tổng vị trí đọc của những người khác: số này đổi tức là có người vừa xem thêm.

    Trình duyệt gửi lại số này ở mỗi lần hỏi, để lúc không có gì mới máy chủ chỉ đọc vài dòng.
    """
    return session.exec(
        select(func.coalesce(func.sum(col(GroupMembership.last_read_revision)), 0)).where(
            GroupMembership.group_id == group_id,
            GroupMembership.user_id != user_id,
            col(GroupMembership.last_opened_at).is_not(None),
        )
    ).one()
