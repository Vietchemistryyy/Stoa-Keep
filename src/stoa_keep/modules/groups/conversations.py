"""Danh sách cuộc trò chuyện của một người: nhóm và chat riêng, kèm tin cuối và số chưa đọc.

Chat riêng là một `UserGroup` có đúng hai thành viên, nên gửi tin, ảnh, emoji và tin mới dùng
chung mọi thứ với nhóm ở `service.py` (ADR-0022).
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, case, col, exists, func, or_, select

from stoa_keep.core.avatars import UserAvatar
from stoa_keep.core.clock import as_utc, to_local, utc_now
from stoa_keep.core.home_cards import HomeCard
from stoa_keep.core.notifications import Notification
from stoa_keep.core.people import Person, find_people, list_people, without_accents
from stoa_keep.core.push import QuietDuration, quiet_end
from stoa_keep.core.users import User
from stoa_keep.modules.groups import service
from stoa_keep.modules.groups.activity import counts_as_unread, describe_activities
from stoa_keep.modules.groups.blocks import list_ids_in_blocks
from stoa_keep.modules.groups.mentions import Mention, list_mentions, mentions_user
from stoa_keep.modules.groups.models import (
    Friendship,
    GroupAvatar,
    GroupMembership,
    GroupMessage,
    UserGroup,
    pair_key_for,
)
from stoa_keep.modules.groups.service import Emoji, list_emoji, split_body


@dataclass(frozen=True)
class Face:
    """Đủ để vẽ ảnh đại diện của một người."""

    user_id: int
    name: str
    avatar_version: str | None  # None là chưa có ảnh, thay bằng chữ cái đầu của tên


@dataclass(frozen=True)
class LastMessage:
    author_name: str
    is_mine: bool
    body_parts: list[str | Emoji | Mention]  # rỗng khi tin chỉ có ảnh
    is_activity: bool  # dòng báo: `body_parts` đã có tên người làm
    is_deleted: bool


@dataclass(frozen=True)
class MuteStatus:
    is_muted: bool
    until: datetime | None  # giờ của người xem; None khi đang tắt là tắt tới khi tự bật lại


@dataclass(frozen=True)
class MissedMessages:
    first_id: int
    count: int


@dataclass(frozen=True)
class Conversation:
    id: int
    name: str
    is_direct: bool
    faces: list[Face]  # chat riêng: người kia; nhóm: tối đa hai người khác; rỗng khi chỉ còn mình
    avatar_version: str | None  # ảnh nhóm; None là chưa đặt, khi đó vẽ theo `faces`
    other_user_id: int | None  # người kia trong chat riêng; None nếu là nhóm hoặc tài khoản đã xóa
    is_favorite: bool
    unread_count: int
    mentions_me: bool  # có tin chưa đọc nhắc tới mình
    last_message: LastMessage | None
    last_active_at: datetime


def _others_in_direct_chats(
    session: Session, user_id: int, group_ids: list[int]
) -> dict[int, User]:
    rows = session.exec(
        select(GroupMembership.group_id, User)
        .join(User, col(User.id) == col(GroupMembership.user_id))
        .where(col(GroupMembership.group_id).in_(group_ids), GroupMembership.user_id != user_id)
    ).all()
    return dict(rows)


def list_faces(session: Session, user_id: int, group_ids: list[int]) -> dict[int, list[Face]]:
    """Tối đa hai người khác trong từng cuộc trò chuyện, người vào sớm hơn đứng trước."""
    rows = session.exec(
        select(GroupMembership.group_id, User)
        .join(User, col(User.id) == col(GroupMembership.user_id))
        .where(col(GroupMembership.group_id).in_(group_ids), GroupMembership.user_id != user_id)
        .order_by(col(GroupMembership.id))
    ).all()
    faces: defaultdict[int, list[Face]] = defaultdict(list)
    for group_id, member in rows:
        if len(faces[group_id]) < 2:
            faces[group_id].append(Face(member.id, member.shown_name, member.avatar_version))
    return faces


def list_group_avatar_versions(
    session: Session, user_id: int, group_ids: list[int]
) -> dict[int, str]:
    """Theo id nhóm; nhóm chưa đặt ảnh hoặc user này không ở trong thì không có."""
    return dict(
        session.exec(
            select(GroupAvatar.group_id, GroupAvatar.version)
            .join(GroupMembership, col(GroupMembership.group_id) == col(GroupAvatar.group_id))
            .where(GroupMembership.user_id == user_id, col(GroupAvatar.group_id).in_(group_ids))
        ).all()
    )


def _direct_name(other: User | None) -> str:
    return other.shown_name if other else "Tài khoản đã xóa"


def conversation_name(session: Session, user_id: int, group: UserGroup) -> str:
    """Tên nhóm; với chat riêng là tên người kia."""
    if group.direct_key is None:
        return group.name
    return _direct_name(_others_in_direct_chats(session, user_id, [group.id]).get(group.id))


def _last_messages(
    session: Session, user_id: int, message_ids: list[int], group_ids: list[int]
) -> dict[int, tuple[LastMessage, datetime]]:
    """Tin cuối của từng nhóm và giờ gửi, theo id nhóm."""
    emoji_by_code = {f":{emoji.name}:": emoji for emoji in list_emoji(session)}
    rows = session.exec(
        select(GroupMessage, User)
        .join(User, col(User.id) == col(GroupMessage.user_id))
        .where(col(GroupMessage.id).in_(message_ids))
    ).all()
    sentences = describe_activities(session, user_id, rows)
    mentions = list_mentions(session, message_ids)
    return {
        message.group_id: (
            LastMessage(
                author.shown_name,
                author.id == user_id,
                split_body(
                    sentences.get(message.id, message.body),
                    emoji_by_code,
                    mentions.get(message.id, {}),
                    user_id,
                ),
                message.activity is not None,
                message.deleted_at is not None,
            ),
            as_utc(message.created_at),
        )
        for message, author in rows
    }


def list_conversations(
    session: Session, user_id: int, current_id: int | None = None
) -> list[Conversation]:
    """Mới có tin hay dòng báo nhất đứng trước. Tin của chính mình không tính là chưa đọc.

    Chat riêng chưa có tin nào thì ẩn, trừ khi đang mở (`current_id`): bấm vào một người rồi thôi
    thì không để lại dòng trống ở danh sách của cả hai.
    """
    readable_message = (
        GroupMessage.group_id == UserGroup.id,
        col(GroupMessage.created_revision) > col(GroupMembership.hidden_up_to_revision),
    )
    unread_count = (
        select(func.count())
        .where(
            *readable_message,
            col(GroupMessage.deleted_at).is_(None),
            GroupMessage.user_id != user_id,
            counts_as_unread(user_id),
            col(GroupMessage.created_revision) > col(GroupMembership.last_read_revision),
        )
        .correlate(UserGroup, GroupMembership)
        .scalar_subquery()
    )
    last_message_id = (
        select(func.max(col(GroupMessage.id)))
        .where(*readable_message)
        .correlate(UserGroup, GroupMembership)
        .scalar_subquery()
    )
    rows = session.exec(
        select(UserGroup, GroupMembership.is_favorite, unread_count, last_message_id)
        .join(GroupMembership, col(GroupMembership.group_id) == col(UserGroup.id))
        .where(GroupMembership.user_id == user_id)
    ).all()
    mentioned_in = set(
        session.exec(
            select(GroupMessage.group_id)
            .join(GroupMembership, col(GroupMembership.group_id) == col(GroupMessage.group_id))
            .where(
                GroupMembership.user_id == user_id,
                col(GroupMessage.created_revision) > col(GroupMembership.last_read_revision),
                col(GroupMessage.created_revision) > col(GroupMembership.hidden_up_to_revision),
                mentions_user(user_id),
            )
        ).all()
    )
    group_ids = [group.id for group, *_ in rows]
    others = _others_in_direct_chats(
        session, user_id, [group.id for group, *_ in rows if group.direct_key]
    )
    faces = list_faces(session, user_id, group_ids)
    avatar_versions = list_group_avatar_versions(session, user_id, group_ids)
    last_messages = _last_messages(
        session, user_id, [message_id for *_, message_id in rows if message_id], group_ids
    )
    conversations = []
    for group, is_favorite, unread, _ in rows:
        last_message, last_active_at = last_messages.get(group.id, (None, as_utc(group.created_at)))
        if group.direct_key and last_message is None and group.id != current_id:
            continue
        other = others.get(group.id)
        conversations.append(
            Conversation(
                id=group.id,
                name=_direct_name(other) if group.direct_key else group.name,
                is_direct=group.direct_key is not None,
                faces=faces.get(group.id, []),
                avatar_version=avatar_versions.get(group.id),
                other_user_id=other.id if other else None,
                is_favorite=is_favorite,
                unread_count=unread,
                mentions_me=group.id in mentioned_in,
                last_message=last_message,
                last_active_at=last_active_at,
            )
        )
    return sorted(conversations, key=lambda item: item.last_active_at, reverse=True)


def find_conversations(
    session: Session, user_id: int, query: str, current_id: int | None = None
) -> tuple[list[Conversation], list[Person]]:
    """Cuộc trò chuyện có tên khớp, và những người khác trong app để bắt đầu chat riêng."""
    wanted = without_accents(query).strip()
    conversations = [
        conversation
        for conversation in list_conversations(session, user_id, current_id)
        if wanted in without_accents(conversation.name)
    ]
    already_listed = {item.other_user_id for item in conversations if item.other_user_id}
    excluded_ids = {user_id, *already_listed, *list_ids_in_blocks(session, user_id)}
    return conversations, find_people(session, user_id, query, excluded_ids)


def open_direct_chat(session: Session, user_id: int, other_user_id: int) -> int:
    """`id` cuộc chat riêng với một người, tạo mới nếu chưa có."""
    if other_user_id == user_id or not list_people(session, [other_user_id]):
        raise service.MemberNotFoundError
    direct_key = pair_key_for(user_id, other_user_id)
    existing = select(UserGroup.id).where(UserGroup.direct_key == direct_key)
    if group_id := session.exec(existing).first():
        return group_id
    group = UserGroup(name="Chat riêng", direct_key=direct_key)
    session.add(group)
    try:
        session.flush()  # để có group.id
    except IntegrityError:  # người kia vừa mở cùng lúc
        session.rollback()
        return session.exec(existing).one()
    session.add_all(
        GroupMembership(user_id=member_id, group_id=group.id)
        for member_id in (user_id, other_user_id)
    )
    session.commit()
    return group.id


def note_opened(session: Session, user_id: int, group_id: int, now: datetime | None = None) -> None:
    membership = _membership(session, user_id, group_id)
    membership.last_opened_at = now or utc_now()
    session.add(membership)
    session.commit()


def find_missed_messages(session: Session, user_id: int, group_id: int) -> MissedMessages | None:
    """Các tin tới từ lần đọc trước. Phải gọi trước khi đánh dấu cuộc trò chuyện là đã đọc."""
    first_id, count = session.exec(
        select(func.min(col(GroupMessage.id)), func.count(col(GroupMessage.id)))
        .join(GroupMembership, col(GroupMembership.group_id) == col(GroupMessage.group_id))
        .where(
            GroupMessage.group_id == group_id,
            GroupMembership.user_id == user_id,
            GroupMessage.user_id != user_id,
            counts_as_unread(user_id),
            col(GroupMessage.deleted_at).is_(None),
            col(GroupMessage.created_revision) > col(GroupMembership.last_read_revision),
            col(GroupMessage.created_revision) > col(GroupMembership.hidden_up_to_revision),
        )
    ).one()
    return MissedMessages(first_id, count) if first_id else None


def last_opened_id(session: Session, user_id: int) -> int | None:
    """Cuộc trò chuyện mở gần nhất mà user còn ở trong; None là chưa mở cuộc nào."""
    return session.exec(
        select(GroupMembership.group_id)
        .where(
            GroupMembership.user_id == user_id,
            col(GroupMembership.last_opened_at).is_not(None),
        )
        .order_by(col(GroupMembership.last_opened_at).desc())
        .limit(1)
    ).first()


def get_avatar(session: Session, viewer_id: int, owner_id: int, version: str) -> bytes:
    """Ảnh của chính mình, của bạn bè, hoặc của người ở cùng cuộc trò chuyện (ADR-0038).

    Người đã rời nhóm vẫn tính, vì tin họ từng gửi còn hiện kèm ảnh.
    """
    viewer_groups = select(GroupMembership.group_id).where(GroupMembership.user_id == viewer_id)
    image = session.exec(
        select(UserAvatar.image)
        .join(User, col(User.id) == col(UserAvatar.user_id))
        .where(
            User.id == owner_id,
            User.avatar_version == version,
            or_(
                exists().where(
                    col(Friendship.pair_key) == pair_key_for(viewer_id, owner_id),
                    col(Friendship.accepted_at).is_not(None),
                ),
                exists().where(
                    col(GroupMembership.user_id) == owner_id,
                    col(GroupMembership.group_id).in_(viewer_groups),
                ),
                exists().where(
                    col(GroupMessage.user_id) == owner_id,
                    col(GroupMessage.group_id).in_(viewer_groups),
                ),
            ),
        )
    ).first()
    if image is None:
        raise service.MemberNotFoundError
    return image


def get_group_avatar(session: Session, user_id: int, group_id: int, version: str) -> bytes:
    """Chỉ thành viên xem được. Đổi ảnh thì địa chỉ cũ hết tác dụng."""
    service.get_group(session, user_id, group_id)
    image = session.exec(
        select(GroupAvatar.image).where(
            GroupAvatar.group_id == group_id, GroupAvatar.version == version
        )
    ).first()
    if image is None:
        raise service.GroupNotFoundError
    return image


def is_favorite(session: Session, user_id: int, group_id: int) -> bool:
    return _membership(session, user_id, group_id).is_favorite


def toggle_favorite(session: Session, user_id: int, group_id: int) -> bool:
    """Chỉ đổi danh sách của user này. Trả trạng thái sau khi đổi."""
    membership = _membership(session, user_id, group_id)
    membership.is_favorite = not membership.is_favorite
    session.add(membership)
    session.commit()
    return membership.is_favorite


def mute_status(
    session: Session, user: User, group_id: int, now: datetime | None = None
) -> MuteStatus:
    membership = _membership(session, user.id, group_id)
    if membership.muted_until and as_utc(membership.muted_until) > (now or utc_now()):
        return MuteStatus(True, to_local(as_utc(membership.muted_until), user.timezone))
    return MuteStatus(membership.is_muted, None)


def mute(
    session: Session,
    user: User,
    group_id: int,
    duration: QuietDuration,
    now: datetime | None = None,
) -> None:
    """Tắt thông báo ngoài trang của riêng user này; "none" là bật lại ngay."""
    membership = _membership(session, user.id, group_id)
    membership.is_muted = duration == "forever"
    membership.muted_until = quiet_end(duration, user.timezone, now or utc_now())
    session.add(membership)
    session.commit()


def _membership(session: Session, user_id: int, group_id: int) -> GroupMembership:
    membership = session.exec(
        select(GroupMembership).where(
            GroupMembership.user_id == user_id, GroupMembership.group_id == group_id
        )
    ).first()
    if membership is None:
        raise service.GroupNotFoundError
    return membership


def home_card(session: Session, user: User) -> HomeCard:
    """Thẻ chat trên trang chủ, đăng ký trong main.py."""
    conversations = list_conversations(session, user.id)
    group_count = sum(not conversation.is_direct for conversation in conversations)
    unread_count = sum(conversation.unread_count for conversation in conversations)
    return HomeCard(
        title="Chat",
        tagline="Chuyện chung, nói với nhau một chỗ.",
        path="/groups",
        figures=[
            ("Đang tham gia", f"{group_count} nhóm" if group_count else "Chưa có"),
            ("Tin chưa đọc", str(unread_count) if unread_count else "Không có"),
        ],
    )


def _unread_detail(message_count: int, mention_count: int) -> str:
    if not message_count:
        return "Bạn vừa được thêm vào nhóm"
    if mention_count:
        return f"Có người nhắc tới bạn, {message_count} tin chưa đọc"
    return f"{message_count} tin chưa đọc"


def unread_notifications(session: Session, user: User) -> list[Notification]:
    """Mỗi nhóm hay chat riêng có tin chưa đọc là một thông báo, đăng ký trong main.py."""
    unread_count = func.count(col(GroupMessage.id))
    # Còn lại là dòng báo mình vừa được thêm vào nhóm
    message_count = func.count(case((col(GroupMessage.activity).is_(None), 1)))
    mention_count = func.count(case((mentions_user(user.id), 1)))
    rows = session.exec(
        select(UserGroup, unread_count, message_count, mention_count)
        .join(GroupMembership, col(GroupMembership.group_id) == col(UserGroup.id))
        .join(GroupMessage, col(GroupMessage.group_id) == col(UserGroup.id))
        .where(
            GroupMembership.user_id == user.id,
            GroupMessage.user_id != user.id,
            counts_as_unread(user.id),
            col(GroupMessage.deleted_at).is_(None),
            col(GroupMessage.created_revision) > col(GroupMembership.last_read_revision),
            col(GroupMessage.created_revision) > col(GroupMembership.hidden_up_to_revision),
            # Luôn đúng khi dòng trên đúng; có index nên không phải đọc lại các tin cũ của nhóm
            col(GroupMessage.changed_revision) > col(GroupMembership.last_read_revision),
        )
        .group_by(col(UserGroup.id))
        .order_by(col(UserGroup.id))
    ).all()
    others = _others_in_direct_chats(
        session, user.id, [group.id for group, *_ in rows if group.direct_key]
    )
    return [
        Notification(
            key=f"group-{group.id}",
            title=_direct_name(others.get(group.id)) if group.direct_key else group.name,
            detail=_unread_detail(messages, mentions),
            path=f"/groups/{group.id}",
            count=count,
        )
        for group, count, messages, mentions in rows
    ]
