"""Trạng thái hoạt động của những người cùng trò chuyện (ADR-0036)."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlmodel import Session, col, or_, select

from stoa_keep.core.clock import as_utc, utc_now
from stoa_keep.core.users import User
from stoa_keep.modules.groups.blocks import list_ids_in_blocks
from stoa_keep.modules.groups.models import Friendship, GroupMembership


@dataclass(frozen=True)
class Presence:
    is_active: bool
    label: str  # rỗng khi không còn gì đáng nói


def describe_presence(last_active_at: datetime | None, now: datetime) -> Presence:
    """Trang đang mở có thể hai phút mới ghi một lần, nên dưới ba phút vẫn là đang hoạt động."""
    if last_active_at is None:
        return Presence(is_active=False, label="")
    quiet_time = now - as_utc(last_active_at)
    quiet_minutes = quiet_time // timedelta(minutes=1)
    if quiet_minutes < 3:
        return Presence(is_active=True, label="Đang hoạt động")
    if quiet_minutes < 60:
        return Presence(is_active=False, label=f"Hoạt động {quiet_minutes} phút trước")
    if quiet_time < timedelta(days=1):
        return Presence(is_active=False, label=f"Hoạt động {quiet_minutes // 60} giờ trước")
    return Presence(is_active=False, label="")


def list_presence(
    session: Session, user_id: int, now: datetime | None = None
) -> dict[int, Presence]:
    """Trạng thái theo id của bạn bè và mọi người ở cùng nhóm hoặc chat riêng với user này.

    Người tự ẩn trạng thái, tài khoản bị khóa và người có chặn giữa hai bên vẫn có trong kết quả
    nhưng không ghi gì, để trang đang mở gỡ được chấm cũ. User này tự ẩn thì cũng không thấy trạng
    thái của ai.
    """
    now = now or utc_now()
    viewer_shows_status = session.exec(
        select(User.shows_activity_status).where(User.id == user_id)
    ).one()
    blocked_ids = list_ids_in_blocks(session, user_id)
    my_groups = select(GroupMembership.group_id).where(GroupMembership.user_id == user_id)
    people_in_my_groups = select(GroupMembership.user_id).where(
        col(GroupMembership.group_id).in_(my_groups)
    )
    friends_i_invited = select(Friendship.receiver_id).where(
        Friendship.user_id == user_id, col(Friendship.accepted_at).is_not(None)
    )
    friends_who_invited_me = select(Friendship.user_id).where(
        Friendship.receiver_id == user_id, col(Friendship.accepted_at).is_not(None)
    )
    rows = session.exec(
        select(
            User.id,
            User.last_active_at,
            col(User.shows_activity_status) & col(User.locked_at).is_(None),
        ).where(
            or_(
                col(User.id).in_(people_in_my_groups),
                col(User.id).in_(friends_i_invited),
                col(User.id).in_(friends_who_invited_me),
            ),
            User.id != user_id,
        )
    ).all()
    return {
        person_id: describe_presence(
            last_active_at
            if viewer_shows_status and is_shown and person_id not in blocked_ids
            else None,
            now,
        )
        for person_id, last_active_at, is_shown in rows
    }
