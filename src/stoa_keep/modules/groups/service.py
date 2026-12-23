"""Logic nghiệp vụ của module nhóm. Không biết gì về HTTP.

Dữ liệu ở đây dùng chung, nên mọi hàm nhận `user_id` của người đang thao tác và kiểm tra họ có trong
nhóm không (ADR-0016). Người ngoài nhận `GroupNotFoundError`, như thể nhóm không tồn tại.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement
from sqlmodel import Session, col, func, select, update

from stoa_keep.core.clock import as_utc, utc_now
from stoa_keep.core.home_cards import HomeCard
from stoa_keep.core.users import User, get_user_by_email
from stoa_keep.modules.groups.models import GroupMembership, GroupMessage, UserGroup


class GroupError(ValueError):
    """Lỗi nghiệp vụ của module nhóm; thông báo viết cho người dùng đọc."""


class GroupNotFoundError(GroupError):
    def __init__(self) -> None:
        super().__init__("Không tìm thấy nhóm này")


class MessageNotFoundError(GroupError):
    def __init__(self) -> None:
        super().__init__("Không tìm thấy tin nhắn này")


class MemberNotFoundError(GroupError):
    def __init__(self) -> None:
        super().__init__("Người này không có trong nhóm")


class GroupLeadRequiredError(GroupError):
    def __init__(self) -> None:
        super().__init__("Chỉ trưởng nhóm làm được việc này")


class InvalidGroupNameError(GroupError):
    pass


class MemberNotAddedError(GroupError):
    pass


class UnknownEmailError(MemberNotAddedError):
    pass


class MessageNotSentError(GroupError):
    pass


# ---------- Nhóm và thành viên ----------


@dataclass(frozen=True)
class GroupSummary:
    id: int
    name: str
    member_count: int
    unread_count: int


@dataclass(frozen=True)
class GroupMember:
    user_id: int
    name: str
    is_lead: bool


def get_group(
    session: Session, user_id: int, group_id: int, *, for_update: bool = False
) -> UserGroup:
    """Nhóm mà user này đang ở trong. `for_update` khóa nhóm để các thay đổi lần lượt từng cái."""
    query = (
        select(UserGroup)
        .join(GroupMembership, col(GroupMembership.group_id) == col(UserGroup.id))
        .where(UserGroup.id == group_id, GroupMembership.user_id == user_id)
    )
    if for_update:
        query = query.with_for_update(of=UserGroup).execution_options(populate_existing=True)
    group = session.exec(query).first()
    if group is None:
        raise GroupNotFoundError
    return group


def list_groups(session: Session, user_id: int) -> list[GroupSummary]:
    """Các nhóm của user, nhóm vào sớm nhất trước. Tin của chính mình không tính là chưa đọc."""
    member_count = (
        select(func.count())
        .where(GroupMembership.group_id == UserGroup.id)
        .correlate(UserGroup)
        .scalar_subquery()
    )
    unread_count = (
        select(func.count())
        .where(
            GroupMessage.group_id == UserGroup.id,
            GroupMessage.user_id != user_id,
            col(GroupMessage.deleted_at).is_(None),
            col(GroupMessage.created_revision) > col(GroupMembership.last_read_revision),
        )
        .correlate(UserGroup, GroupMembership)
        .scalar_subquery()
    )
    rows = session.exec(
        select(UserGroup.id, UserGroup.name, member_count, unread_count)
        .join(GroupMembership, col(GroupMembership.group_id) == col(UserGroup.id))
        .where(GroupMembership.user_id == user_id)
        .order_by(col(GroupMembership.id))
    ).all()
    return [GroupSummary(*row) for row in rows]


def list_members(session: Session, user_id: int, group_id: int) -> list[GroupMember]:
    """Vào sớm nhất trước; người đầu tiên là trưởng nhóm."""
    get_group(session, user_id, group_id)
    members = session.exec(
        select(User)
        .join(GroupMembership, col(GroupMembership.user_id) == col(User.id))
        .where(GroupMembership.group_id == group_id)
        .order_by(col(GroupMembership.id))
    ).all()
    return [
        GroupMember(member.id, member.shown_name, is_lead=position == 0)
        for position, member in enumerate(members)
    ]


def _count_groups(session: Session, user_id: int) -> int:
    return session.exec(select(func.count()).where(GroupMembership.user_id == user_id)).one()


def create_group(session: Session, user_id: int, name: str) -> UserGroup:
    """Tạo nhóm; người tạo vào đầu tiên nên là trưởng nhóm."""
    name = " ".join(name.replace("\0", " ").split())
    if not name:
        raise InvalidGroupNameError("Bạn chưa đặt tên nhóm")
    if len(name) > 60:
        raise InvalidGroupNameError(f"Tên nhóm dài {len(name)} ký tự, tối đa 60 ký tự")
    if _count_groups(session, user_id) >= 20:
        raise InvalidGroupNameError("Bạn đang ở trong 20 nhóm, là mức tối đa")
    group = UserGroup(name=name)
    session.add(group)
    session.flush()  # để có group.id
    session.add(GroupMembership(user_id=user_id, group_id=group.id))
    session.commit()
    session.refresh(group)
    return group


def add_member(session: Session, user_id: int, group_id: int, email: str) -> None:
    """Trưởng nhóm thêm một tài khoản có sẵn. Người mới đọc được cả tin cũ của nhóm."""
    group = get_group(session, user_id, group_id, for_update=True)
    members = list_members(session, user_id, group_id)
    if members[0].user_id != user_id:
        raise GroupLeadRequiredError
    if not email.strip():
        raise MemberNotAddedError("Bạn chưa nhập email")
    new_member = get_user_by_email(session, email)
    if new_member is None:
        raise UnknownEmailError("Chưa có tài khoản nào dùng email này")
    if any(member.user_id == new_member.id for member in members):
        raise MemberNotAddedError("Người này đã ở trong nhóm")
    if len(members) >= 30:
        raise MemberNotAddedError("Nhóm đã đủ 30 người, là mức tối đa")
    if _count_groups(session, new_member.id) >= 20:
        raise MemberNotAddedError("Người này đang ở trong quá nhiều nhóm")
    session.add(GroupMembership(user_id=new_member.id, group_id=group.id))
    session.commit()


def remove_member(session: Session, user_id: int, group_id: int, member_user_id: int) -> None:
    """Tự rời nhóm, hoặc trưởng nhóm mời một người ra. Tin họ đã gửi vẫn ở lại.

    Người cuối cùng rời đi thì xóa cả nhóm, vì không còn ai đọc được nó nữa.
    """
    group = get_group(session, user_id, group_id, for_update=True)
    members = list_members(session, user_id, group_id)
    if user_id not in (member_user_id, members[0].user_id):
        raise GroupLeadRequiredError
    membership = session.exec(
        select(GroupMembership).where(
            GroupMembership.group_id == group_id, GroupMembership.user_id == member_user_id
        )
    ).first()
    if membership is None:
        raise MemberNotFoundError
    session.delete(group if len(members) == 1 else membership)
    session.commit()


# ---------- Tin nhắn ----------


@dataclass(frozen=True)
class MessageView:
    id: int
    body: str
    author_name: str
    is_mine: bool
    sent_at: datetime


@dataclass(frozen=True)
class MessagePage:
    messages: list[MessageView]  # cũ nhất trước
    has_older: bool


@dataclass(frozen=True)
class MessageChanges:
    """Những gì đã đổi sau số thứ tự mà trình duyệt đang có; `revision` là số để hỏi lần sau."""

    new_messages: list[MessageView]
    deleted_ids: list[int]
    revision: int


def _message_views(rows: Sequence[tuple[GroupMessage, User]], user_id: int) -> list[MessageView]:
    return [
        MessageView(
            id=message.id,
            body=message.body,
            author_name=author.shown_name,
            is_mine=author.id == user_id,
            sent_at=as_utc(message.created_at),
        )
        for message, author in rows
    ]


def _mark_read(session: Session, user_id: int, group_id: int, revision: int) -> None:
    session.exec(
        update(GroupMembership)
        .where(
            col(GroupMembership.user_id) == user_id,
            col(GroupMembership.group_id) == group_id,
            col(GroupMembership.last_read_revision) < revision,
        )
        .values(last_read_revision=revision)
    )
    session.commit()


def _message_page(
    session: Session, user_id: int, group_id: int, limited_to: ColumnElement[bool]
) -> MessagePage:
    """50 tin mới nhất trong số các tin thỏa điều kiện `limited_to`."""
    rows = session.exec(
        select(GroupMessage, User)
        .join(User, col(User.id) == col(GroupMessage.user_id))
        .where(
            GroupMessage.group_id == group_id, col(GroupMessage.deleted_at).is_(None), limited_to
        )
        .order_by(col(GroupMessage.id).desc())
        .limit(51)
    ).all()
    return MessagePage(_message_views(rows[:50][::-1], user_id), has_older=len(rows) > 50)


def read_latest_messages(session: Session, user_id: int, group_id: int, up_to: int) -> MessagePage:
    """Tin mới nhất, dừng ở số thứ tự `up_to` để lần hỏi sau không trả lại tin đã hiện."""
    get_group(session, user_id, group_id)
    page = _message_page(session, user_id, group_id, col(GroupMessage.created_revision) <= up_to)
    _mark_read(session, user_id, group_id, up_to)
    return page


def read_older_messages(
    session: Session, user_id: int, group_id: int, before_id: int
) -> MessagePage:
    get_group(session, user_id, group_id)
    return _message_page(session, user_id, group_id, col(GroupMessage.id) < before_id)


def list_changes(
    session: Session, user_id: int, group_id: int, after: int
) -> MessageChanges | None:
    """Tin mới và tin bị xóa sau số thứ tự `after`; None là không có gì mới.

    Trình duyệt gọi hàm này vài giây một lần, nên khi không có gì mới chỉ đọc đúng một dòng.
    """
    group = get_group(session, user_id, group_id)
    if group.last_revision <= after:
        return None
    latest_revision = group.last_revision
    rows = session.exec(
        select(GroupMessage, User)
        .join(User, col(User.id) == col(GroupMessage.user_id))
        .where(GroupMessage.group_id == group_id, col(GroupMessage.changed_revision) > after)
        .order_by(col(GroupMessage.changed_revision))
        .limit(200)
    ).all()
    # Còn nhiều hơn 200 thay đổi thì lần hỏi sau lấy tiếp từ dòng cuối cùng của lần này
    if rows:
        last_row_revision = rows[-1][0].changed_revision
        latest_revision = (
            last_row_revision if len(rows) == 200 else max(latest_revision, last_row_revision)
        )
    changes = MessageChanges(
        new_messages=_message_views(
            [row for row in rows if row[0].deleted_at is None and row[0].created_revision > after],
            user_id,
        ),
        deleted_ids=[
            message.id
            for message, _ in rows
            if message.deleted_at is not None and message.created_revision <= after
        ],
        revision=latest_revision,
    )
    _mark_read(session, user_id, group_id, latest_revision)
    return changes


def send_message(
    session: Session, user_id: int, group_id: int, body: str, now: datetime | None = None
) -> GroupMessage:
    now = now or utc_now()
    # Trình duyệt gửi xuống dòng thành \r\n; Postgres không lưu được ký tự \0
    body = body.replace("\r\n", "\n").replace("\0", "").strip()
    group = get_group(session, user_id, group_id, for_update=True)
    if not body:
        raise MessageNotSentError("Bạn chưa viết gì")
    if len(body) > 2000:
        raise MessageNotSentError(f"Tin dài {len(body)} ký tự, tối đa 2.000 ký tự")
    sent_last_minute = session.exec(
        select(func.count()).where(
            GroupMessage.user_id == user_id,
            col(GroupMessage.created_at) > now - timedelta(minutes=1),
        )
    ).one()
    if sent_last_minute >= 20:
        raise MessageNotSentError("Bạn gửi hơi nhanh. Hãy chờ một phút rồi gửi tiếp")
    group.last_revision += 1
    message = GroupMessage(
        user_id=user_id,
        group_id=group_id,
        body=body,
        created_revision=group.last_revision,
        changed_revision=group.last_revision,
        created_at=now,
    )
    session.add_all([group, message])
    session.commit()
    session.refresh(message)
    return message


def delete_message(
    session: Session, user_id: int, group_id: int, message_id: int, now: datetime | None = None
) -> None:
    """Người gửi xóa tin của mình. Tin của người khác thì coi như không tìm thấy."""
    group = get_group(session, user_id, group_id, for_update=True)
    message = session.exec(
        select(GroupMessage).where(
            GroupMessage.id == message_id,
            GroupMessage.group_id == group_id,
            GroupMessage.user_id == user_id,
            col(GroupMessage.deleted_at).is_(None),
        )
    ).first()
    if message is None:
        raise MessageNotFoundError
    group.last_revision += 1
    message.body = ""
    message.deleted_at = now or utc_now()
    message.changed_revision = group.last_revision
    session.add_all([group, message])
    session.commit()


def home_card(session: Session, user: User) -> HomeCard:
    """Thẻ nhóm trên trang chủ, đăng ký trong main.py."""
    groups = list_groups(session, user.id)
    unread_count = sum(group.unread_count for group in groups)
    return HomeCard(
        title="Nhóm",
        tagline="Chuyện chung, nói với nhau một chỗ.",
        path="/groups",
        figures=[
            ("Đang tham gia", f"{len(groups)} nhóm" if groups else "Chưa có"),
            ("Tin chưa đọc", str(unread_count) if unread_count else "Không có"),
        ],
    )
