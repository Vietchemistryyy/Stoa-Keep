"""Thẻ cá nhân mở từ ảnh đại diện hoặc tên được nhắc trong chat, và ai đã thả cảm xúc vào tin."""

from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from sqlmodel import Session, col, exists, or_, select

from stoa_keep.core.users import User
from stoa_keep.modules.groups import service
from stoa_keep.modules.groups.blocks import block_status
from stoa_keep.modules.groups.models import (
    Friendship,
    GroupMembership,
    GroupMessage,
    GroupMessageMention,
    MessageReaction,
    pair_key_for,
)

type Relation = Literal["self", "friend", "received", "sent", "none"]


@dataclass(frozen=True)
class PersonCard:
    user_id: int
    name: str
    avatar_version: str | None
    # self: chính mình; received: người này đang chờ mình đồng ý; sent: mình đang chờ họ
    relation: Relation
    is_member: bool  # False khi người này đã rời nhóm, chỉ còn tin cũ
    is_locked: bool  # tài khoản đang bị khóa thì không nhắn riêng hay kết bạn được
    is_blocked: bool  # mình đã chặn người này; không cho biết khi họ chặn mình


@dataclass(frozen=True)
class Reactor:
    user_id: int
    name: str
    avatar_version: str | None
    is_viewer: bool


@dataclass(frozen=True)
class ReactionPeople:
    emoji: service.Emoji
    people: list[Reactor]  # thả trước đứng trước
    is_mine: bool


def _relation(session: Session, viewer_id: int, person_id: int) -> Relation:
    if person_id == viewer_id:
        return "self"
    friendship = session.exec(
        select(Friendship).where(Friendship.pair_key == pair_key_for(viewer_id, person_id))
    ).first()
    if friendship is None:
        return "none"
    if friendship.accepted_at:
        return "friend"
    return "sent" if friendship.user_id == viewer_id else "received"


def get_person_card(session: Session, viewer_id: int, group_id: int, person_id: int) -> PersonCard:
    """Chỉ mở được thẻ của người trong nhóm, người có tin hoặc từng được nhắc tên trong nhóm."""
    service.get_group(session, viewer_id, group_id)
    is_member = (
        exists()
        .where(col(GroupMembership.user_id) == person_id, col(GroupMembership.group_id) == group_id)
        .correlate(None)
    )
    has_messages = (
        exists()
        .where(col(GroupMessage.user_id) == person_id, col(GroupMessage.group_id) == group_id)
        .correlate(None)
    )
    is_mentioned = (
        exists()
        .where(
            col(GroupMessageMention.user_id) == person_id,
            col(GroupMessageMention.message_id) == col(GroupMessage.id),
            col(GroupMessage.group_id) == group_id,
        )
        .correlate(None)
    )
    person = session.exec(
        select(User).where(User.id == person_id, or_(is_member, has_messages, is_mentioned))
    ).first()
    if person is None:
        raise service.MemberNotFoundError
    return PersonCard(
        user_id=person_id,
        name=person.shown_name,
        avatar_version=person.avatar_version,
        relation=_relation(session, viewer_id, person_id),
        is_member=session.exec(select(is_member)).one(),
        is_locked=person.locked_at is not None,
        is_blocked=block_status(session, viewer_id, pair_key_for(viewer_id, person_id)) == "by_me",
    )


def list_reaction_people(
    session: Session, viewer_id: int, group_id: int, message_id: int
) -> list[ReactionPeople]:
    """Ai đã thả cảm xúc gì vào một tin, emoji được thả sớm nhất đứng trước.

    Người đã rời nhóm vẫn có tên nhưng chỉ hiện chữ cái đầu, vì ảnh của họ có thể không còn xem
    được (ADR-0038).
    """
    service.get_message(session, viewer_id, group_id, message_id)
    emoji_by_name = {emoji.name: emoji for emoji in service.list_emoji(session)}
    member_ids = set(
        session.exec(
            select(GroupMembership.user_id).where(GroupMembership.group_id == group_id)
        ).all()
    )
    rows = session.exec(
        select(MessageReaction.emoji_name, User)
        .join(User, col(User.id) == col(MessageReaction.user_id))
        .where(MessageReaction.message_id == message_id)
        .order_by(col(MessageReaction.id))
    ).all()
    people: defaultdict[str, list[Reactor]] = defaultdict(list)
    for emoji_name, person in rows:
        people[emoji_name].append(
            Reactor(
                user_id=person.id,
                name=person.shown_name,
                avatar_version=person.avatar_version if person.id in member_ids else None,
                is_viewer=person.id == viewer_id,
            )
        )
    return [
        ReactionPeople(
            emoji_by_name[name], reactors, any(reactor.is_viewer for reactor in reactors)
        )
        for name, reactors in people.items()
        if name in emoji_by_name
    ]
