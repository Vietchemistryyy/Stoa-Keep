"""Logic nghiệp vụ của module nhóm. Không biết gì về HTTP.

Dữ liệu ở đây dùng chung, nên mọi hàm nhận `user_id` của người đang thao tác và kiểm tra họ có trong
nhóm không (ADR-0016). Người ngoài nhận `GroupNotFoundError`, như thể nhóm không tồn tại.
"""

import re
import unicodedata
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import cast

from sqlalchemy import ColumnElement
from sqlalchemy.orm import QueryableAttribute, defer
from sqlmodel import Session, col, delete, func, select, update
from sqlmodel.sql.expression import Select

from stoa_keep.core.clock import as_utc, utc_now
from stoa_keep.core.home_cards import HomeCard
from stoa_keep.core.notifications import Notification
from stoa_keep.core.people import Person, find_people
from stoa_keep.core.pictures import InvalidPictureError
from stoa_keep.core.users import User, get_user_by_email
from stoa_keep.modules.groups.images import prepare_emoji, prepare_group_image
from stoa_keep.modules.groups.models import (
    GroupEmoji,
    GroupImage,
    GroupMembership,
    GroupMessage,
    MessageReaction,
    UserGroup,
)


class GroupError(ValueError):
    """Lỗi nghiệp vụ của module nhóm; thông báo viết cho người dùng đọc."""


class GroupNotFoundError(GroupError):
    def __init__(self) -> None:
        super().__init__("Không tìm thấy nhóm này")


class MessageNotFoundError(GroupError):
    def __init__(self) -> None:
        super().__init__("Không tìm thấy tin nhắn này")


class EmojiNotFoundError(GroupError):
    def __init__(self) -> None:
        super().__init__("Không tìm thấy emoji này")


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


class EmojiNotAddedError(GroupError):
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
            col(GroupMessage.created_revision) > col(GroupMembership.hidden_up_to_revision),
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


def _list_members_as_lead(session: Session, user_id: int, group_id: int) -> list[GroupMember]:
    members = list_members(session, user_id, group_id)
    if members[0].user_id != user_id:
        raise GroupLeadRequiredError
    return members


def suggest_members(session: Session, user_id: int, group_id: int, query: str) -> list[Person]:
    """Người chưa ở trong nhóm có tên khớp với `query`; chỉ trưởng nhóm tìm được."""
    member_ids = {member.user_id for member in _list_members_as_lead(session, user_id, group_id)}
    return find_people(session, query, excluded_ids=member_ids)


def _hidden_up_to(session: Session, group: UserGroup, shared_since: datetime | None) -> int:
    """Số thứ tự của tin cuối cùng gửi trước `shared_since`; 0 là không ẩn tin nào."""
    if shared_since is None:
        return 0
    return session.exec(
        select(func.coalesce(func.max(col(GroupMessage.created_revision)), 0)).where(
            GroupMessage.group_id == group.id, col(GroupMessage.created_at) < shared_since
        )
    ).one()


def add_members(
    session: Session,
    user_id: int,
    group_id: int,
    new_user_ids: list[int],
    shared_days: int | None,
    now: datetime | None = None,
) -> None:
    """Trưởng nhóm thêm một hay nhiều tài khoản có sẵn; một người không thêm được thì không thêm ai.

    `shared_days` là số ngày tin cũ mà người mới đọc được: 0 là không chia sẻ, None là toàn bộ.
    """
    now = now or utc_now()
    group = get_group(session, user_id, group_id, for_update=True)
    members = _list_members_as_lead(session, user_id, group_id)
    if shared_days is not None and not 0 <= shared_days <= 365:
        raise MemberNotAddedError("Số ngày chia sẻ phải từ 1 tới 365")
    new_users = session.exec(
        select(User).where(col(User.id).in_(new_user_ids), col(User.locked_at).is_(None))
    ).all()
    if not new_users or len(new_users) < len(set(new_user_ids)):
        raise MemberNotAddedError("Bạn chưa chọn ai trong danh sách gợi ý")
    member_ids = {member.user_id for member in members}
    if any(new_user.id in member_ids for new_user in new_users):
        raise MemberNotAddedError("Người này đã ở trong nhóm")
    if len(members) + len(new_users) > 30:
        raise MemberNotAddedError("Nhóm có tối đa 30 người")
    for new_user in new_users:
        if _count_groups(session, new_user.id) >= 20:
            raise MemberNotAddedError(f"{new_user.shown_name} đang ở trong quá nhiều nhóm")
    if shared_days == 0:
        hidden_up_to = group.last_revision
    else:
        shared_since = None if shared_days is None else now - timedelta(days=shared_days)
        hidden_up_to = _hidden_up_to(session, group, shared_since)
    for new_user in sorted(new_users, key=lambda user: new_user_ids.index(user.id)):
        session.add(
            GroupMembership(
                user_id=new_user.id, group_id=group.id, hidden_up_to_revision=hidden_up_to
            )
        )
    session.commit()


def find_new_member_by_email(session: Session, user_id: int, group_id: int, email: str) -> int:
    """`id` của tài khoản dùng đúng email này: gõ cả email thì không cần chọn trong gợi ý."""
    _list_members_as_lead(session, user_id, group_id)
    user = get_user_by_email(session, email)
    if user is None:
        raise UnknownEmailError("Chưa có tài khoản nào dùng email này")
    return user.id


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


# ---------- Dung lượng ảnh ----------


def _image_storage_problem(session: Session, user_id: int, added_bytes: int) -> str | None:
    """Lý do không lưu thêm được ảnh hay emoji; None là còn chỗ.

    Database miễn phí chỉ có 1 GB cho cả app, nên ảnh có mức trần riêng (ADR-0017).
    """
    image_total = func.coalesce(func.sum(col(GroupImage.byte_size)), 0)
    emoji_total = func.coalesce(func.sum(col(GroupEmoji.byte_size)), 0)
    own_bytes = (
        session.exec(select(image_total).where(GroupImage.user_id == user_id)).one()
        + session.exec(select(emoji_total).where(GroupEmoji.user_id == user_id)).one()
    )
    if own_bytes + added_bytes > 30 * 1024 * 1024:
        return "Bạn đã gửi đủ 30 MB ảnh, là mức tối đa. Hãy xóa bớt tin có ảnh cũ của bạn"
    all_bytes = session.exec(select(image_total)).one() + session.exec(select(emoji_total)).one()
    if all_bytes + added_bytes > 300 * 1024 * 1024:
        return "Kho ảnh chung của app đã đầy. Hãy báo người quản trị"
    return None


# ---------- Emoji ----------


@dataclass(frozen=True)
class Emoji:
    """Viết trong tin là `:name:`. Emoji có sẵn có `drawing`, emoji của nhóm có `id`."""

    name: str
    drawing: str | None = None  # tên file trong web/static/emoji/
    id: int | None = None
    added_by: int | None = None


BUILTIN_EMOJI = (
    Emoji("thích", drawing="like"),
    Emoji("yêu", drawing="love"),
    Emoji("haha", drawing="laugh"),
    Emoji("wow", drawing="surprised"),
    Emoji("buồn", drawing="sad"),
    Emoji("giận", drawing="angry"),
    Emoji("hoan-hô", drawing="celebrate"),
    Emoji("cảm-ơn", drawing="thanks"),
)


def list_emoji(session: Session, user_id: int, group_id: int) -> list[Emoji]:
    """Emoji dùng được trong nhóm: có sẵn trước, rồi tới emoji nhóm tự thêm theo thứ tự thêm."""
    get_group(session, user_id, group_id)
    rows = session.exec(
        select(GroupEmoji.name, GroupEmoji.id, GroupEmoji.user_id)
        .where(GroupEmoji.group_id == group_id)
        .order_by(col(GroupEmoji.id))
    ).all()
    return [
        *BUILTIN_EMOJI,
        *(Emoji(name, id=emoji_id, added_by=added_by) for name, emoji_id, added_by in rows),
    ]


def add_emoji(session: Session, user_id: int, group_id: int, name: str, image_file: bytes) -> None:
    """Thành viên nào cũng thêm được. Tên bỏ dấu hai chấm ở hai đầu, khoảng trắng thành gạch nối."""
    get_group(session, user_id, group_id)
    name = "-".join(unicodedata.normalize("NFC", name).lower().strip(": ").split())
    if not re.fullmatch(r"[\w-]{2,30}", name):
        raise EmojiNotAddedError("Tên emoji dài 2 tới 30 ký tự, chỉ gồm chữ, số, gạch nối")
    # Xử lý ảnh trước khi khóa nhóm, như lúc gửi tin
    try:
        image = prepare_emoji(image_file)
    except InvalidPictureError as error:
        raise EmojiNotAddedError(str(error)) from error

    get_group(session, user_id, group_id, for_update=True)
    existing = list_emoji(session, user_id, group_id)
    if any(emoji.name == name for emoji in existing):
        raise EmojiNotAddedError(f"Nhóm đã có emoji tên {name}")
    if len(existing) - len(BUILTIN_EMOJI) >= 50:
        raise EmojiNotAddedError("Nhóm đã có 50 emoji, là mức tối đa")
    if problem := _image_storage_problem(session, user_id, len(image.content)):
        raise EmojiNotAddedError(problem)
    session.add(
        GroupEmoji(
            user_id=user_id,
            group_id=group_id,
            name=name,
            content=image.content,
            content_type=image.content_type,
            byte_size=len(image.content),
        )
    )
    session.commit()


def get_emoji(session: Session, user_id: int, group_id: int, emoji_id: int) -> GroupEmoji:
    get_group(session, user_id, group_id)
    emoji = session.exec(
        select(GroupEmoji).where(GroupEmoji.id == emoji_id, GroupEmoji.group_id == group_id)
    ).first()
    if emoji is None:
        raise EmojiNotFoundError
    return emoji


def delete_emoji(session: Session, user_id: int, group_id: int, emoji_id: int) -> None:
    """Người thêm hoặc trưởng nhóm xóa được. Cảm xúc dùng emoji này mất theo.

    Trang đang mở của người khác chỉ thấy thay đổi khi tải lại.
    """
    get_group(session, user_id, group_id, for_update=True)
    emoji = get_emoji(session, user_id, group_id, emoji_id)
    if user_id not in (emoji.user_id, list_members(session, user_id, group_id)[0].user_id):
        raise GroupLeadRequiredError
    session.exec(
        delete(MessageReaction).where(
            col(MessageReaction.emoji_name) == emoji.name,
            col(MessageReaction.message_id).in_(
                select(GroupMessage.id).where(GroupMessage.group_id == group_id)
            ),
        )
    )
    session.delete(emoji)
    session.commit()


def _split_emoji(body: str, emoji_by_code: dict[str, Emoji]) -> list[str | Emoji]:
    """Tách `tối nay :yêu: nhé` thành chữ và emoji. Tên không có trong nhóm thì giữ là chữ."""
    parts = re.split("(" + "|".join(map(re.escape, emoji_by_code)) + ")", body)
    return [emoji_by_code.get(part, part) for part in parts if part]


# ---------- Tin nhắn ----------


@dataclass(frozen=True)
class MessageImage:
    id: int
    width: int
    height: int


@dataclass(frozen=True)
class ReactionView:
    emoji: Emoji
    people: list[str]  # tên người đã thả, thả trước đứng trước
    is_mine: bool


@dataclass(frozen=True)
class MessageView:
    id: int
    body: str
    body_parts: list[str | Emoji]
    author_name: str
    is_mine: bool
    sent_at: datetime
    image: MessageImage | None
    reactions: list[ReactionView]


@dataclass(frozen=True)
class MessagePage:
    messages: list[MessageView]  # cũ nhất trước
    has_older: bool


@dataclass(frozen=True)
class MessageChanges:
    """Những gì đã đổi sau số thứ tự mà trình duyệt đang có; `revision` là số để hỏi lần sau."""

    new_messages: list[MessageView]
    changed_messages: list[MessageView]  # tin đã có trên trang, vừa được thả hoặc bỏ cảm xúc
    deleted_ids: list[int]
    revision: int


type MessageRow = tuple[GroupMessage, User, GroupImage]


def _is_shared_with(user_id: int, group_id: int) -> ColumnElement[bool]:
    """Bỏ các tin cũ mà người này không được chia sẻ khi vào nhóm. Mọi chỗ đọc tin đều phải dùng."""
    hidden_up_to = (
        select(GroupMembership.hidden_up_to_revision)
        .where(GroupMembership.user_id == user_id, GroupMembership.group_id == group_id)
        .scalar_subquery()
    )
    return col(GroupMessage.created_revision) > hidden_up_to


def _select_messages(user_id: int, group_id: int) -> Select[GroupMessage, User, GroupImage]:
    """Tin mà user đọc được, kèm người gửi và ảnh; nội dung ảnh để trình duyệt tải riêng."""
    return (
        select(GroupMessage, User, GroupImage)
        .join(User, col(User.id) == col(GroupMessage.user_id))
        .outerjoin(GroupImage, col(GroupImage.message_id) == col(GroupMessage.id))
        .where(GroupMessage.group_id == group_id, _is_shared_with(user_id, group_id))
        .options(defer(cast(QueryableAttribute[bytes], GroupImage.content)))
    )


def _list_reactions(
    session: Session, user_id: int, message_ids: list[int], emoji_by_name: dict[str, Emoji]
) -> dict[int, list[ReactionView]]:
    """Cảm xúc của từng tin, emoji được thả sớm nhất đứng trước."""
    rows = session.exec(
        select(MessageReaction, User)
        .join(User, col(User.id) == col(MessageReaction.user_id))
        .where(col(MessageReaction.message_id).in_(message_ids))
        .order_by(col(MessageReaction.id))
    ).all()
    people: defaultdict[tuple[int, str], list[User]] = defaultdict(list)
    for reaction, person in rows:
        people[reaction.message_id, reaction.emoji_name].append(person)
    reactions: defaultdict[int, list[ReactionView]] = defaultdict(list)
    for (message_id, emoji_name), group_of_people in people.items():
        # Emoji có thể vừa bị người khác thêm hoặc xóa giữa hai truy vấn
        if emoji_name not in emoji_by_name:
            continue
        reactions[message_id].append(
            ReactionView(
                emoji=emoji_by_name[emoji_name],
                people=[person.shown_name for person in group_of_people],
                is_mine=any(person.id == user_id for person in group_of_people),
            )
        )
    return reactions


def _message_views(
    session: Session, user_id: int, group_id: int, rows: Sequence[MessageRow]
) -> list[MessageView]:
    if not rows:
        return []
    emoji = list_emoji(session, user_id, group_id)
    emoji_by_code = {f":{item.name}:": item for item in emoji}
    reactions = _list_reactions(
        session, user_id, [message.id for message, *_ in rows], {item.name: item for item in emoji}
    )
    return [
        MessageView(
            id=message.id,
            body=message.body,
            body_parts=_split_emoji(message.body, emoji_by_code),
            author_name=author.shown_name,
            is_mine=author.id == user_id,
            sent_at=as_utc(message.created_at),
            image=MessageImage(image.id, image.width, image.height) if image else None,
            reactions=reactions.get(message.id, []),
        )
        for message, author, image in rows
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
        _select_messages(user_id, group_id)
        .where(col(GroupMessage.deleted_at).is_(None), limited_to)
        .order_by(col(GroupMessage.id).desc())
        .limit(51)
    ).all()
    return MessagePage(
        _message_views(session, user_id, group_id, rows[:50][::-1]), has_older=len(rows) > 50
    )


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
    """Tin mới, tin bị xóa và tin có cảm xúc vừa đổi sau số thứ tự `after`; None là không có gì mới.

    Trình duyệt gọi hàm này vài giây một lần, nên khi không có gì mới chỉ đọc đúng một dòng.
    """
    group = get_group(session, user_id, group_id)
    if group.last_revision <= after:
        return None
    latest_revision = group.last_revision
    rows = session.exec(
        _select_messages(user_id, group_id)
        .where(col(GroupMessage.changed_revision) > after)
        .order_by(col(GroupMessage.changed_revision))
        .limit(200)
    ).all()
    # Còn nhiều hơn 200 thay đổi thì lần hỏi sau lấy tiếp từ dòng cuối cùng của lần này
    if rows:
        last_row_revision = rows[-1][0].changed_revision
        latest_revision = (
            last_row_revision if len(rows) == 200 else max(latest_revision, last_row_revision)
        )
    views = _message_views(
        session, user_id, group_id, [row for row in rows if row[0].deleted_at is None]
    )
    new_ids = {message.id for message, *_ in rows if message.created_revision > after}
    changes = MessageChanges(
        new_messages=[view for view in views if view.id in new_ids],
        changed_messages=[view for view in views if view.id not in new_ids],
        deleted_ids=[
            message.id
            for message, *_ in rows
            if message.deleted_at is not None and message.created_revision <= after
        ],
        revision=latest_revision,
    )
    _mark_read(session, user_id, group_id, latest_revision)
    return changes


def _check_sending_speed(session: Session, user_id: int, now: datetime) -> None:
    sent_last_minute = session.exec(
        select(func.count()).where(
            GroupMessage.user_id == user_id,
            col(GroupMessage.created_at) > now - timedelta(minutes=1),
        )
    ).one()
    if sent_last_minute >= 20:
        raise MessageNotSentError("Bạn gửi hơi nhanh. Hãy chờ một phút rồi gửi tiếp")


def send_message(
    session: Session,
    user_id: int,
    group_id: int,
    body: str,
    image_file: bytes | None = None,
    now: datetime | None = None,
) -> GroupMessage:
    """Gửi một tin có chữ, có ảnh, hoặc cả hai."""
    now = now or utc_now()
    # Trình duyệt gửi xuống dòng thành \r\n; Postgres không lưu được ký tự \0
    body = body.replace("\r\n", "\n").replace("\0", "").strip()
    get_group(session, user_id, group_id)
    if not body and image_file is None:
        raise MessageNotSentError("Bạn chưa viết gì")
    if len(body) > 2000:
        raise MessageNotSentError(f"Tin dài {len(body)} ký tự, tối đa 2.000 ký tự")
    _check_sending_speed(session, user_id, now)
    # Xử lý ảnh trước khi khóa nhóm: việc này lâu, người khác vẫn phải nhắn tin được
    try:
        image = prepare_group_image(image_file) if image_file is not None else None
    except InvalidPictureError as error:
        raise MessageNotSentError(str(error)) from error

    group = get_group(session, user_id, group_id, for_update=True)
    if image and (problem := _image_storage_problem(session, user_id, len(image.content))):
        raise MessageNotSentError(problem)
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
    if image is not None:
        session.flush()  # để có message.id
        session.add(
            GroupImage(
                user_id=user_id,
                message_id=message.id,
                content=image.content,
                content_type=image.content_type,
                byte_size=len(image.content),
                width=image.width,
                height=image.height,
            )
        )
    session.commit()
    session.refresh(message)
    return message


def get_image(session: Session, user_id: int, group_id: int, image_id: int) -> GroupImage:
    get_group(session, user_id, group_id)
    image = session.exec(
        select(GroupImage)
        .join(GroupMessage, col(GroupMessage.id) == col(GroupImage.message_id))
        .where(
            GroupImage.id == image_id,
            GroupMessage.group_id == group_id,
            _is_shared_with(user_id, group_id),
        )
    ).first()
    if image is None:
        raise MessageNotFoundError
    return image


def toggle_reaction(
    session: Session, user_id: int, group_id: int, message_id: int, emoji_name: str
) -> MessageView:
    """Thả một emoji vào tin, hoặc bỏ nếu mình đã thả emoji đó. Trả tin sau khi đổi."""
    group = get_group(session, user_id, group_id, for_update=True)
    message = session.exec(
        select(GroupMessage).where(
            GroupMessage.id == message_id,
            GroupMessage.group_id == group_id,
            col(GroupMessage.deleted_at).is_(None),
            _is_shared_with(user_id, group_id),
        )
    ).first()
    if message is None:
        raise MessageNotFoundError
    if all(emoji.name != emoji_name for emoji in list_emoji(session, user_id, group_id)):
        raise EmojiNotFoundError
    own_reaction = session.exec(
        select(MessageReaction).where(
            MessageReaction.message_id == message_id,
            MessageReaction.user_id == user_id,
            MessageReaction.emoji_name == emoji_name,
        )
    ).first()
    if own_reaction:
        session.delete(own_reaction)
    else:
        session.add(MessageReaction(user_id=user_id, message_id=message_id, emoji_name=emoji_name))
    group.last_revision += 1
    message.changed_revision = group.last_revision
    session.add_all([group, message])
    session.commit()
    rows = session.exec(
        _select_messages(user_id, group_id).where(GroupMessage.id == message_id)
    ).all()
    return _message_views(session, user_id, group_id, rows)[0]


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
    session.exec(delete(GroupImage).where(col(GroupImage.message_id) == message.id))
    session.exec(delete(MessageReaction).where(col(MessageReaction.message_id) == message.id))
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


def unread_notifications(session: Session, user: User) -> list[Notification]:
    """Mỗi nhóm có tin chưa đọc là một thông báo, đăng ký trong main.py."""
    unread_count = func.count(col(GroupMessage.id))
    rows = session.exec(
        select(UserGroup.id, UserGroup.name, unread_count)
        .join(GroupMembership, col(GroupMembership.group_id) == col(UserGroup.id))
        .join(GroupMessage, col(GroupMessage.group_id) == col(UserGroup.id))
        .where(
            GroupMembership.user_id == user.id,
            GroupMessage.user_id != user.id,
            col(GroupMessage.deleted_at).is_(None),
            col(GroupMessage.created_revision) > col(GroupMembership.last_read_revision),
            col(GroupMessage.created_revision) > col(GroupMembership.hidden_up_to_revision),
            # Luôn đúng khi dòng trên đúng; có index nên không phải đọc lại các tin cũ của nhóm
            col(GroupMessage.changed_revision) > col(GroupMembership.last_read_revision),
        )
        .group_by(col(UserGroup.id), col(UserGroup.name))
        .order_by(col(UserGroup.id))
    ).all()
    return [
        Notification(
            key=f"group-{group_id}",
            title=name,
            detail=f"{count} tin chưa đọc",
            path=f"/groups/{group_id}",
            count=count,
        )
        for group_id, name, count in rows
    ]
