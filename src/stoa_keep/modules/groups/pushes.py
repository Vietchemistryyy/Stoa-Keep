"""Soạn thông báo ngoài trang cho những việc vừa xảy ra trong nhóm, và chọn người nhận.

Không ai nhận thông báo về việc do chính mình làm. Ai đã tắt cuộc trò chuyện thì chỉ còn nhận khi
được nhắc tên.
"""

from dataclasses import replace

from sqlmodel import Session, col, or_, select

from stoa_keep.core.clock import utc_now
from stoa_keep.core.money import Money
from stoa_keep.core.push import PushMessage, is_push_paused
from stoa_keep.core.users import User
from stoa_keep.modules.groups.activity import counts_as_unread
from stoa_keep.modules.groups.mentions import list_mentions
from stoa_keep.modules.groups.models import (
    GroupExpense,
    GroupExpenseShare,
    GroupMembership,
    GroupMessage,
    UserGroup,
)
from stoa_keep.modules.groups.service import get_group


def _listeners(session: Session, group_id: int, actor: User) -> list[int]:
    return list(
        session.exec(
            select(GroupMembership.user_id).where(
                GroupMembership.group_id == group_id,
                GroupMembership.user_id != actor.id,
                col(GroupMembership.is_muted).is_(False),
                or_(
                    col(GroupMembership.muted_until).is_(None),
                    col(GroupMembership.muted_until) <= utc_now(),
                ),
            )
        ).all()
    )


def new_message_pushes(
    session: Session, sender: User, message: GroupMessage
) -> list[tuple[list[int], PushMessage]]:
    """Người được nhắc tên nhận câu riêng. Chat riêng lấy tên người gửi làm tiêu đề."""
    group = session.get_one(UserGroup, message.group_id)
    text = " ".join(message.body.split()) or "Đã gửi một ảnh"
    preview = text if len(text) <= 140 else f"{text[:139]}…"
    is_direct = group.direct_key is not None
    push = PushMessage(
        key=f"group-{group.id}",
        title=sender.shown_name if is_direct else group.name,
        body=preview if is_direct else f"{sender.shown_name}: {preview}",
        discreet_body="Có tin nhắn mới" if is_direct else f"{sender.shown_name} vừa nhắn tin",
        path=f"/groups/{group.id}",
    )
    mentioned_ids = list(list_mentions(session, [message.id]).get(message.id, {}))
    if not mentioned_ids:
        return [(_listeners(session, group.id, sender), push)]
    mention_push = replace(
        push,
        body=f"{sender.shown_name} nhắc tới bạn: {preview}",
        discreet_body=f"{sender.shown_name} nhắc tới bạn",
    )
    others = set(_listeners(session, group.id, sender)) - set(mentioned_ids)
    return [(mentioned_ids, mention_push), (sorted(others), push)]


def added_to_group_push(session: Session, actor: User, group_id: int) -> PushMessage:
    group = session.get_one(UserGroup, group_id)
    return PushMessage(
        key=f"group-{group_id}",
        title=group.name,
        body=f"{actor.shown_name} vừa thêm bạn vào nhóm",
        path=f"/groups/{group_id}",
    )


def new_message_alert(session: Session, user: User, group_id: int) -> PushMessage | None:
    """Tin chưa đọc mới nhất, để báo ngay trong trang đang mở. None là không có gì cần báo.

    Dùng lại câu chữ và cách chọn người nhận của thông báo ngoài trang, nên tạm im, tắt cuộc trò
    chuyện và nhắc tên có hiệu lực như nhau ở cả hai nơi.
    """
    get_group(session, user.id, group_id)
    if is_push_paused(user):
        return None
    latest = session.exec(
        select(GroupMessage, User)
        .join(User, col(User.id) == col(GroupMessage.user_id))
        .join(GroupMembership, col(GroupMembership.group_id) == col(GroupMessage.group_id))
        .where(
            GroupMessage.group_id == group_id,
            GroupMembership.user_id == user.id,
            GroupMessage.user_id != user.id,
            counts_as_unread(user.id),
            col(GroupMessage.deleted_at).is_(None),
            col(GroupMessage.created_revision) > col(GroupMembership.last_read_revision),
            col(GroupMessage.created_revision) > col(GroupMembership.hidden_up_to_revision),
        )
        .order_by(col(GroupMessage.id).desc())
        .limit(1)
    ).first()
    if latest is None:
        return None
    message, sender = latest
    if message.activity:
        return added_to_group_push(session, sender, group_id)
    for recipient_ids, push in new_message_pushes(session, sender, message):
        if user.id in recipient_ids:
            return push
    return None


def friend_request_push(sender: User) -> PushMessage:
    return PushMessage(
        key="friend-requests",
        title=sender.shown_name,
        body="Muốn kết bạn với bạn",
        path="/groups/friends",
    )


def friend_accepted_push(accepter: User) -> PushMessage:
    return PushMessage(
        key=f"friend-{accepter.id}",
        title=accepter.shown_name,
        body="Đã đồng ý kết bạn với bạn",
        path="/groups/friends",
        is_on_bell=False,
    )


def expense_pushes(
    session: Session, actor: User, expense: GroupExpense
) -> list[tuple[list[int], PushMessage]]:
    """Mỗi người có phần trong khoản chi nhận một thông báo riêng, nói rõ phần của họ."""
    group = session.get_one(UserGroup, expense.group_id)
    payer = session.get_one(User, expense.user_id)
    listeners = _listeners(session, group.id, actor)
    shares = dict(
        session.exec(
            select(GroupExpenseShare.user_id, GroupExpenseShare.amount_minor).where(
                GroupExpenseShare.expense_id == expense.id
            )
        ).all()
    )
    total = Money(expense.amount_minor, expense.currency)
    pushes = []
    for user_id in listeners:
        if user_id not in shares and user_id != payer.id:
            continue
        if expense.is_settlement:
            body = (
                f"{actor.shown_name} đã nhận {total} bạn trả"
                if user_id == payer.id
                else f"{payer.shown_name} đã trả bạn {total}"
            )
        elif user_id == payer.id:
            body = f"{actor.shown_name} ghi khoản bạn trả: {expense.description}, {total}"
        else:
            share = Money(shares[user_id], expense.currency)
            body = f"{expense.description}: {payer.shown_name} trả {total}, phần của bạn {share}"
        push = PushMessage(
            key=f"group-{group.id}-expenses",
            title=group.name,
            body=body,
            discreet_body="Có khoản chi chung mới liên quan tới bạn",
            path=f"/groups/{group.id}/expenses",
            is_on_bell=False,
        )
        pushes.append(([user_id], push))
    return pushes
