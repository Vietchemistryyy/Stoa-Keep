"""Kết bạn: lời mời, đồng ý, danh sách bạn bè (ADR-0034). Chặn và bỏ chặn (ADR-0051).

Bạn bè chỉ để tìm nhau nhanh; nhắn riêng không cần là bạn bè (`conversations.open_direct_chat`).
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, func, or_, select, update

from stoa_keep.core.clock import utc_now
from stoa_keep.core.notifications import Notification
from stoa_keep.core.people import Person, find_people, list_people
from stoa_keep.core.users import User
from stoa_keep.modules.groups.blocks import block_status, list_ids_in_blocks
from stoa_keep.modules.groups.models import Friendship, UserBlock, pair_key_for
from stoa_keep.modules.groups.person_cards import Relation
from stoa_keep.modules.groups.service import GroupError, MemberNotFoundError


class FriendshipNotFoundError(GroupError):
    def __init__(self) -> None:
        super().__init__("Không tìm thấy lời mời hay người bạn này")


class BlockNotFoundError(GroupError):
    def __init__(self) -> None:
        super().__init__("Bạn không chặn người này")


class FriendRequestNotSentError(GroupError):
    pass


@dataclass(frozen=True)
class Friendships:
    friends: list[Person]  # theo tên
    received: list[Person]  # lời mời đang chờ mình trả lời, mới nhất trước
    sent: list[Person]  # lời mời mình đã gửi, mới nhất trước


def _other_ids(session: Session, user_id: int) -> tuple[list[int], list[int], list[int]]:
    """`id` của bạn bè, người mời mình và người mình mời, mới nhất trước."""
    friend_ids, received_ids, sent_ids = [], [], []
    rows = session.exec(
        select(Friendship)
        .where(or_(Friendship.user_id == user_id, Friendship.receiver_id == user_id))
        .order_by(col(Friendship.id).desc())
    ).all()
    for friendship in rows:
        is_sender = friendship.user_id == user_id
        other_id = friendship.receiver_id if is_sender else friendship.user_id
        if friendship.accepted_at:
            friend_ids.append(other_id)
        elif is_sender:
            sent_ids.append(other_id)
        else:
            received_ids.append(other_id)
    return friend_ids, received_ids, sent_ids


def list_friendships(session: Session, user_id: int) -> Friendships:
    """Bỏ qua tài khoản đang bị khóa."""
    friend_ids, received_ids, sent_ids = _other_ids(session, user_id)
    return Friendships(
        friends=sorted(list_people(session, friend_ids), key=lambda person: person.name.casefold()),
        received=list_people(session, received_ids),
        sent=list_people(session, sent_ids),
    )


def count_received_requests(session: Session, user_id: int) -> int:
    """Số lời mời đang chờ mình trả lời, hiện cạnh mục Bạn bè."""
    return len(list_friendships(session, user_id).received)


def list_relations(session: Session, user_id: int) -> dict[int, Relation]:
    """Quan hệ với bạn bè và người đang có lời mời; ai không có trong đây là chưa có gì."""
    friend_ids, received_ids, sent_ids = _other_ids(session, user_id)
    return {
        **dict.fromkeys(friend_ids, "friend"),
        **dict.fromkeys(received_ids, "received"),
        **dict.fromkeys(sent_ids, "sent"),
    }


def find_new_friends(session: Session, user_id: int, query: str) -> list[Person]:
    """Người có email hoặc tên khớp mà chưa là bạn, chưa có lời mời và không ai chặn ai."""
    friend_ids, received_ids, sent_ids = _other_ids(session, user_id)
    blocked_ids = list_ids_in_blocks(session, user_id)
    return find_people(
        session,
        user_id,
        query,
        excluded_ids={user_id, *friend_ids, *received_ids, *sent_ids, *blocked_ids},
    )


def send_friend_request(
    session: Session, user_id: int, other_user_id: int, now: datetime | None = None
) -> bool:
    """Trả True khi hai người thành bạn bè ngay, vì người kia đã mời mình trước.

    Đã là bạn hoặc đã mời rồi thì báo lỗi, để người nhận không bị thông báo lặp lại.
    """
    if other_user_id == user_id or not list_people(session, [other_user_id]):
        raise MemberNotFoundError
    waiting_count = session.exec(
        select(func.count(col(Friendship.id))).where(
            Friendship.user_id == user_id, col(Friendship.accepted_at).is_(None)
        )
    ).one()
    pair_key = pair_key_for(user_id, other_user_id)
    match block_status(session, user_id, pair_key):
        case "by_me":
            raise FriendRequestNotSentError("Bạn đã chặn người này. Hãy bỏ chặn trước")
        case "by_them":
            raise FriendRequestNotSentError("Bạn không gửi được lời mời cho người này")
    existing = select(Friendship).where(Friendship.pair_key == pair_key)
    friendship = session.exec(existing).first()
    if friendship is None:
        if waiting_count >= 50:
            raise FriendRequestNotSentError(
                "Bạn có 50 lời mời chưa được trả lời, là mức tối đa. Hãy rút bớt lời mời cũ"
            )
        session.add(Friendship(user_id=user_id, receiver_id=other_user_id, pair_key=pair_key))
        try:
            session.commit()
            return False
        except IntegrityError:  # người kia vừa mời cùng lúc
            session.rollback()
            friendship = session.exec(existing).one()
    if friendship.accepted_at:
        raise FriendRequestNotSentError("Hai bạn đã là bạn bè")
    if friendship.user_id == user_id:
        raise FriendRequestNotSentError("Bạn đã gửi lời mời cho người này")
    accept_friend_request(session, user_id, other_user_id, now)
    return True


def accept_friend_request(
    session: Session, user_id: int, sender_id: int, now: datetime | None = None
) -> None:
    """Chỉ người nhận đồng ý được. Lời mời vừa bị rút lại thì báo không tìm thấy."""
    accepted = session.exec(
        update(Friendship)
        .where(
            col(Friendship.user_id) == sender_id,
            col(Friendship.receiver_id) == user_id,
            col(Friendship.accepted_at).is_(None),
        )
        .values(accepted_at=now or utc_now())
    )
    session.commit()
    if not accepted.rowcount:
        raise FriendshipNotFoundError


def remove_friendship(session: Session, user_id: int, other_user_id: int) -> None:
    """Từ chối, rút lời mời hoặc hủy kết bạn. Cuộc chat riêng và tin cũ vẫn còn."""
    removed = session.exec(
        delete(Friendship).where(col(Friendship.pair_key) == pair_key_for(user_id, other_user_id))
    )
    session.commit()
    if not removed.rowcount:
        raise FriendshipNotFoundError


def list_blocked_people(session: Session, user_id: int) -> list[Person]:
    """Người mình đã chặn, mới nhất trước. Không cho biết ai đã chặn mình."""
    blocked_ids = session.exec(
        select(UserBlock.blocked_user_id)
        .where(UserBlock.user_id == user_id)
        .order_by(col(UserBlock.id).desc())
    ).all()
    return list_people(session, list(blocked_ids))


def block_person(session: Session, user_id: int, other_user_id: int) -> None:
    """Chặn, đồng thời bỏ quan hệ bạn bè và lời mời đang chờ. Người kia không nhận thông báo.

    Đã chặn rồi thì không làm gì thêm. Tài khoản đang bị khóa cũng chặn được, vì có thể được mở lại.
    """
    if other_user_id == user_id or session.get(User, other_user_id) is None:
        raise MemberNotFoundError
    pair_key = pair_key_for(user_id, other_user_id)
    if block_status(session, user_id, pair_key) == "by_me":
        return
    session.exec(delete(Friendship).where(col(Friendship.pair_key) == pair_key))
    session.add(UserBlock(user_id=user_id, blocked_user_id=other_user_id, pair_key=pair_key))
    try:
        session.commit()
    except IntegrityError:  # vừa bấm chặn ở một trang khác
        session.rollback()


def unblock_person(session: Session, user_id: int, other_user_id: int) -> None:
    """Chỉ người đã chặn bỏ chặn được. Muốn là bạn bè lại thì phải mời lại."""
    removed = session.exec(
        delete(UserBlock).where(
            col(UserBlock.user_id) == user_id, col(UserBlock.blocked_user_id) == other_user_id
        )
    )
    session.commit()
    if not removed.rowcount:
        raise BlockNotFoundError


def request_notifications(session: Session, user: User) -> list[Notification]:
    """Lời mời đang chờ trả lời gộp thành một thông báo, đăng ký trong main.py."""
    senders = session.exec(
        select(User)
        .join(Friendship, col(Friendship.user_id) == col(User.id))
        .where(
            Friendship.receiver_id == user.id,
            col(Friendship.accepted_at).is_(None),
            col(User.locked_at).is_(None),
        )
        .order_by(col(Friendship.id).desc())
    ).all()
    if not senders:
        return []
    others = f" và {len(senders) - 1} người khác" if len(senders) > 1 else ""
    return [
        Notification(
            key="friend-requests",
            title="Lời mời kết bạn",
            detail=f"{senders[0].shown_name}{others} muốn kết bạn với bạn",
            path="/groups/friends",
            count=len(senders),
        )
    ]
