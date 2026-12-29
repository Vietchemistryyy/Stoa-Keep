"""Logic nghiệp vụ của module nhóm. Không biết gì về HTTP.

Dữ liệu ở đây dùng chung, nên mọi hàm nhận `user_id` của người đang thao tác và kiểm tra họ có trong
nhóm không (ADR-0016). Người ngoài nhận `GroupNotFoundError`, như thể nhóm không tồn tại.
"""

import hashlib
import re
import unicodedata
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import cast

from sqlalchemy import ColumnElement, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import QueryableAttribute, defer
from sqlmodel import Session, col, delete, func, select, update
from sqlmodel.sql.expression import Select

from stoa_keep.core.avatars import InvalidAvatarError, prepare_avatar
from stoa_keep.core.clock import as_utc, utc_now
from stoa_keep.core.people import Person, find_people
from stoa_keep.core.pictures import InvalidPictureError
from stoa_keep.core.users import User, get_user_by_email
from stoa_keep.modules.groups.activity import describe_activities, record_activity
from stoa_keep.modules.groups.blocks import block_status, list_ids_in_blocks
from stoa_keep.modules.groups.images import prepare_emoji, prepare_group_image
from stoa_keep.modules.groups.link_previews import PagePreview
from stoa_keep.modules.groups.links import Link, first_link, split_links, without_links
from stoa_keep.modules.groups.mentions import (
    Mention,
    find_mentions,
    list_mentions,
    split_mentions,
)
from stoa_keep.modules.groups.models import (
    GroupAvatar,
    GroupImage,
    GroupLinkPreview,
    GroupMembership,
    GroupMessage,
    GroupMessageMention,
    MessageReaction,
    SharedEmoji,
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


class InvalidGroupAvatarError(GroupError):
    pass


class MemberNotAddedError(GroupError):
    pass


class UnknownEmailError(MemberNotAddedError):
    pass


class MessageNotSentError(GroupError):
    pass


class MessageNotEditedError(GroupError):
    pass


class EmojiNotAddedError(GroupError):
    pass


class MessageNotPinnedError(GroupError):
    pass


class DirectChatBlockedError(GroupError):
    pass


# ---------- Nhóm và thành viên ----------


@dataclass(frozen=True)
class GroupMember:
    user_id: int
    name: str
    is_lead: bool
    avatar_version: str | None  # None là chưa có ảnh đại diện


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


def list_members(session: Session, user_id: int, group_id: int) -> list[GroupMember]:
    """Trưởng nhóm đứng đầu, rồi tới người vào sớm nhất."""
    get_group(session, user_id, group_id)
    members = session.exec(
        select(User)
        .join(GroupMembership, col(GroupMembership.user_id) == col(User.id))
        .where(GroupMembership.group_id == group_id)
        .order_by(col(GroupMembership.is_lead).desc(), col(GroupMembership.id))
    ).all()
    return [
        GroupMember(
            member.id,
            member.shown_name,
            is_lead=position == 0,
            avatar_version=member.avatar_version,
        )
        for position, member in enumerate(members)
    ]


def _count_groups(session: Session, user_id: int) -> int:
    """Số nhóm đang tham gia, không tính chat riêng."""
    return session.exec(
        select(func.count(col(GroupMembership.id)))
        .join(UserGroup, col(UserGroup.id) == col(GroupMembership.group_id))
        .where(GroupMembership.user_id == user_id, col(UserGroup.direct_key).is_(None))
    ).one()


def _clean_group_name(name: str) -> str:
    name = " ".join(name.replace("\0", " ").split())
    if not name:
        raise InvalidGroupNameError("Bạn chưa đặt tên nhóm")
    if len(name) > 60:
        raise InvalidGroupNameError(f"Tên nhóm dài {len(name)} ký tự, tối đa 60 ký tự")
    return name


def _find_addable_users(
    session: Session, user_id: int, new_user_ids: list[int], member_ids: set[int]
) -> list[User]:
    """Các tài khoản sắp được `user_id` thêm vào nhóm đang có `member_ids`, theo thứ tự đã chọn.

    Một người không thêm được thì báo lỗi cho cả lượt, để không ai bị bỏ sót mà không hay.
    """
    new_users = session.exec(
        select(User).where(col(User.id).in_(new_user_ids), col(User.locked_at).is_(None))
    ).all()
    if not new_users or len(new_users) < len(set(new_user_ids)):
        raise MemberNotAddedError("Bạn chưa chọn ai trong danh sách gợi ý")
    if any(new_user.id in member_ids for new_user in new_users):
        raise MemberNotAddedError("Người này đã ở trong nhóm")
    if len(member_ids) + len(new_users) > 30:
        raise MemberNotAddedError("Nhóm có tối đa 30 người")
    blocked_ids = list_ids_in_blocks(session, user_id)
    for new_user in new_users:
        if new_user.id in blocked_ids:
            raise MemberNotAddedError(f"Bạn không thêm được {new_user.shown_name} vào nhóm")
        if _count_groups(session, new_user.id) >= 20:
            raise MemberNotAddedError(f"{new_user.shown_name} đang ở trong quá nhiều nhóm")
    return sorted(new_users, key=lambda user: new_user_ids.index(user.id))


def create_group(
    session: Session, user_id: int, name: str, new_user_ids: Sequence[int] = ()
) -> UserGroup:
    """Tạo nhóm cùng những người được chọn; người tạo vào đầu tiên nên là trưởng nhóm.

    Có người không thêm được thì không tạo nhóm.
    """
    name = _clean_group_name(name)
    if _count_groups(session, user_id) >= 20:
        raise InvalidGroupNameError("Bạn đang ở trong 20 nhóm, là mức tối đa")
    new_users = (
        _find_addable_users(session, user_id, list(new_user_ids), {user_id}) if new_user_ids else []
    )
    group = UserGroup(name=name)
    session.add(group)
    session.flush()  # để có group.id
    session.add(GroupMembership(user_id=user_id, group_id=group.id))
    session.flush()  # để người tạo có id nhỏ nhất, tức là vào sớm nhất
    record_activity(session, group, user_id, "group_created")
    if new_users:
        session.add_all(
            GroupMembership(
                user_id=new_user.id, group_id=group.id, last_read_revision=group.last_revision
            )
            for new_user in new_users
        )
        # `detail` để trống: nhóm vừa tạo chưa có tin cũ nào để nói có chia sẻ hay không
        record_activity(
            session,
            group,
            user_id,
            "members_added",
            people_ids=[new_user.id for new_user in new_users],
        )
    session.commit()
    session.refresh(group)
    return group


def rename_group(
    session: Session, user_id: int, group_id: int, name: str, now: datetime | None = None
) -> None:
    """Thành viên nào cũng đổi được, vì dòng báo nói rõ ai đổi. Chat riêng không có tên để đổi."""
    now = now or utc_now()
    group = get_group(session, user_id, group_id, for_update=True)
    if group.direct_key:
        raise GroupNotFoundError
    name = _clean_group_name(name)
    if name == group.name:
        return
    if _is_too_fast(session, user_id, now):
        raise InvalidGroupNameError("Bạn thao tác hơi nhanh. Hãy chờ một phút rồi đổi tên")
    group.name = name
    record_activity(session, group, user_id, "group_renamed", detail=name, now=now)
    session.commit()


def change_group_avatar(
    session: Session,
    user_id: int,
    group_id: int,
    image_file: bytes | None,
    now: datetime | None = None,
) -> None:
    """Đặt ảnh nhóm, None là gỡ ảnh. Như tên nhóm: ai cũng đổi được, chat riêng thì không."""
    now = now or utc_now()
    get_group(session, user_id, group_id)
    # Xử lý ảnh trước khi khóa nhóm, như lúc gửi tin
    try:
        image = prepare_avatar(image_file) if image_file is not None else None
    except InvalidAvatarError as error:
        raise InvalidGroupAvatarError(str(error)) from error

    group = get_group(session, user_id, group_id, for_update=True)
    if group.direct_key:
        raise GroupNotFoundError
    version = hashlib.sha256(image).hexdigest() if image else None
    avatar = session.get(GroupAvatar, group_id, populate_existing=True)
    if version == (avatar.version if avatar else None):
        return
    if _is_too_fast(session, user_id, now):
        raise InvalidGroupAvatarError("Bạn thao tác hơi nhanh. Hãy chờ một phút rồi đổi ảnh")
    if avatar:
        session.delete(avatar)
        session.flush()  # xóa dòng cũ trước khi thêm dòng mới cùng khóa
    if image and version:
        session.add(GroupAvatar(group_id=group_id, user_id=user_id, version=version, image=image))
    record_activity(
        session, group, user_id, "avatar_changed" if image else "avatar_removed", now=now
    )
    session.commit()


def _list_members_as_lead(session: Session, user_id: int, group_id: int) -> list[GroupMember]:
    group = get_group(session, user_id, group_id)
    members = list_members(session, user_id, group_id)
    if members[0].user_id != user_id or group.direct_key:
        raise GroupLeadRequiredError
    return members


def suggest_members(session: Session, user_id: int, group_id: int, query: str) -> list[Person]:
    """Người chưa ở trong nhóm có tên khớp với `query`; chỉ trưởng nhóm tìm được."""
    member_ids = {member.user_id for member in _list_members_as_lead(session, user_id, group_id)}
    return find_people(
        session, user_id, query, excluded_ids=member_ids | list_ids_in_blocks(session, user_id)
    )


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
    Tin cũ được chia sẻ không tính là chưa đọc.
    """
    now = now or utc_now()
    group = get_group(session, user_id, group_id, for_update=True)
    members = _list_members_as_lead(session, user_id, group_id)
    if shared_days is not None and not 0 <= shared_days <= 365:
        raise MemberNotAddedError("Số ngày chia sẻ phải từ 1 tới 365")
    new_users = _find_addable_users(
        session, user_id, new_user_ids, {member.user_id for member in members}
    )
    if shared_days == 0:
        hidden_up_to = group.last_revision
    else:
        shared_since = None if shared_days is None else now - timedelta(days=shared_days)
        hidden_up_to = _hidden_up_to(session, group, shared_since)
    for new_user in new_users:
        session.add(
            GroupMembership(
                user_id=new_user.id,
                group_id=group.id,
                hidden_up_to_revision=hidden_up_to,
                last_read_revision=group.last_revision,
            )
        )
    record_activity(
        session,
        group,
        user_id,
        "members_added",
        people_ids=[new_user.id for new_user in new_users],
        detail="all" if shared_days is None else str(shared_days),
        now=now,
    )
    session.commit()


def find_new_member_by_email(session: Session, user_id: int, group_id: int, email: str) -> int:
    """`id` của tài khoản dùng đúng email này: gõ cả email thì không cần chọn trong gợi ý."""
    _list_members_as_lead(session, user_id, group_id)
    user = get_user_by_email(session, email)
    if user is None:
        raise UnknownEmailError("Chưa có tài khoản nào dùng email này")
    return user.id


def transfer_lead(session: Session, user_id: int, group_id: int, new_lead_id: int) -> None:
    """Trưởng nhóm trao vai trò cho một thành viên khác và ở lại làm thành viên thường."""
    group = get_group(session, user_id, group_id, for_update=True)
    members = _list_members_as_lead(session, user_id, group_id)
    if new_lead_id not in {member.user_id for member in members}:
        raise MemberNotFoundError
    if new_lead_id == user_id:
        return
    session.exec(
        update(GroupMembership)
        .where(col(GroupMembership.group_id) == group_id)
        .values(is_lead=col(GroupMembership.user_id) == new_lead_id)
    )
    record_activity(session, group, user_id, "lead_changed", people_ids=[new_lead_id])
    session.commit()


def remove_member(session: Session, user_id: int, group_id: int, member_user_id: int) -> None:
    """Tự rời nhóm, hoặc trưởng nhóm mời một người ra. Tin họ đã gửi vẫn ở lại.

    Người cuối cùng rời đi thì xóa cả nhóm, vì không còn ai đọc được nó nữa. Chat riêng luôn đủ hai
    người nên không rời được.
    """
    group = get_group(session, user_id, group_id, for_update=True)
    members = list_members(session, user_id, group_id)
    if user_id not in (member_user_id, members[0].user_id) or group.direct_key:
        raise GroupLeadRequiredError
    membership = session.exec(
        select(GroupMembership).where(
            GroupMembership.group_id == group_id, GroupMembership.user_id == member_user_id
        )
    ).first()
    if membership is None:
        raise MemberNotFoundError
    if len(members) == 1:
        session.delete(group)
    else:
        session.delete(membership)
        if member_user_id != user_id:
            record_activity(session, group, user_id, "member_removed", people_ids=[member_user_id])
        else:
            was_lead = members[0].user_id == user_id
            new_lead_ids = [members[1].user_id] if was_lead else []
            record_activity(session, group, user_id, "member_left", people_ids=new_lead_ids)
    session.commit()


# ---------- Dung lượng ảnh ----------


def _image_storage_problem(session: Session, user_id: int, added_bytes: int) -> str | None:
    """Lý do không lưu thêm được ảnh hay emoji; None là còn chỗ.

    Database miễn phí chỉ có 1 GB cho cả app, nên ảnh có mức trần riêng (ADR-0017).
    """
    image_total = func.coalesce(func.sum(col(GroupImage.byte_size)), 0)
    emoji_total = func.coalesce(func.sum(col(SharedEmoji.byte_size)), 0)
    preview_total = func.coalesce(func.sum(col(GroupLinkPreview.byte_size)), 0)
    own_bytes = (
        session.exec(select(image_total).where(GroupImage.user_id == user_id)).one()
        + session.exec(select(emoji_total).where(SharedEmoji.added_by == user_id)).one()
        + session.exec(select(preview_total).where(GroupLinkPreview.user_id == user_id)).one()
    )
    if own_bytes + added_bytes > 30 * 1024 * 1024:
        return "Bạn đã gửi đủ 30 MB ảnh, là mức tối đa. Hãy xóa bớt tin có ảnh cũ của bạn"
    all_bytes = sum(
        session.exec(select(total)).one() for total in (image_total, emoji_total, preview_total)
    )
    if all_bytes + added_bytes > 300 * 1024 * 1024:
        return "Kho ảnh chung của app đã đầy. Hãy báo người quản trị"
    return None


# ---------- Emoji ----------


@dataclass(frozen=True)
class Emoji:
    """Viết trong tin là `:name:`. Emoji có sẵn có `drawing`, emoji trong kho chung có `id`."""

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
    Emoji("cười", drawing="smile"),
    Emoji("nháy-mắt", drawing="wink"),
    Emoji("lè-lưỡi", drawing="tongue"),
    Emoji("hôn", drawing="kiss"),
    Emoji("khóc", drawing="cry"),
    Emoji("chán", drawing="bored"),
)


def list_emoji(session: Session) -> list[Emoji]:
    """Emoji dùng được ở mọi cuộc trò chuyện: có sẵn trước, rồi tới kho chung theo thứ tự thêm.

    Tên trong kho có thể thành emoji có sẵn ở bản sau; khi ấy hình trong kho được giữ.
    """
    rows = session.exec(
        select(SharedEmoji.name, SharedEmoji.id, SharedEmoji.added_by).order_by(col(SharedEmoji.id))
    ).all()
    shared_names = {name for name, _, _ in rows}
    return [
        *(emoji for emoji in BUILTIN_EMOJI if emoji.name not in shared_names),
        *(Emoji(name, id=emoji_id, added_by=added_by) for name, emoji_id, added_by in rows),
    ]


def add_emoji(session: Session, user_id: int, name: str, image_file: bytes) -> None:
    """Ai cũng thêm được. Tên bỏ dấu hai chấm ở hai đầu, khoảng trắng thành gạch nối."""
    name = "-".join(unicodedata.normalize("NFC", name).lower().strip(": ").split())
    if not re.fullmatch(r"[\w-]{2,30}", name):
        raise EmojiNotAddedError("Tên emoji dài 2 tới 30 ký tự, chỉ gồm chữ, số, gạch nối")
    try:
        image = prepare_emoji(image_file)
    except InvalidPictureError as error:
        raise EmojiNotAddedError(str(error)) from error

    existing = list_emoji(session)
    if any(emoji.name == name for emoji in existing):
        raise EmojiNotAddedError(f"Kho đã có emoji tên {name}, hãy chọn tên khác")
    if sum(emoji.added_by == user_id for emoji in existing) >= 50:
        raise EmojiNotAddedError("Bạn đã thêm 50 emoji, là mức tối đa")
    if problem := _image_storage_problem(session, user_id, len(image.content)):
        raise EmojiNotAddedError(problem)
    session.add(
        SharedEmoji(
            added_by=user_id,
            name=name,
            content=image.content,
            content_type=image.content_type,
            byte_size=len(image.content),
        )
    )
    try:
        session.commit()
    except IntegrityError as error:  # người khác vừa thêm cùng tên
        session.rollback()
        raise EmojiNotAddedError(f"Kho đã có emoji tên {name}, hãy chọn tên khác") from error


def get_emoji(session: Session, emoji_id: int) -> SharedEmoji:
    emoji = session.get(SharedEmoji, emoji_id)
    if emoji is None:
        raise EmojiNotFoundError
    return emoji


def delete_emoji(session: Session, user: User, emoji_id: int) -> None:
    """Người thêm hoặc quản trị viên xóa được. Cảm xúc dùng emoji này mất theo ở mọi nơi.

    Trang đang mở của người khác chỉ thấy thay đổi khi tải lại.
    """
    emoji = get_emoji(session, emoji_id)
    if emoji.added_by != user.id and not user.is_admin:
        raise EmojiNotFoundError
    session.exec(delete(MessageReaction).where(col(MessageReaction.emoji_name) == emoji.name))
    session.delete(emoji)
    session.commit()


def split_emoji(body: str, emoji_by_code: dict[str, Emoji]) -> list[str | Emoji]:
    """Tách `tối nay :yêu: nhé` thành chữ và emoji. Tên không có trong kho thì giữ là chữ."""
    parts = re.split("(" + "|".join(map(re.escape, emoji_by_code)) + ")", body)
    return [emoji_by_code.get(part, part) for part in parts if part]


# ---------- Tin nhắn ----------


@dataclass(frozen=True)
class MessageImage:
    id: int
    width: int
    height: int


@dataclass(frozen=True)
class LinkPreview:
    url: str
    site_name: str
    title: str
    description: str
    is_video: bool
    image_width: int  # 0 là thẻ không có ảnh
    image_height: int


@dataclass(frozen=True)
class ReactionView:
    emoji: Emoji
    people: list[str]  # tên người đã thả, thả trước đứng trước
    is_mine: bool


@dataclass(frozen=True)
class QuotedMessage:
    """Đoạn trích của tin gốc trong một tin trả lời."""

    id: int
    body_parts: list[str | Emoji | Mention | Link]  # rỗng khi tin gốc chỉ có ảnh
    author_name: str
    is_mine: bool


@dataclass(frozen=True)
class MessageView:
    id: int
    body: str
    body_parts: list[str | Emoji | Mention | Link]
    author_id: int
    author_name: str
    author_avatar_version: str | None
    is_mine: bool
    sent_at: datetime
    image: MessageImage | None
    link_preview: LinkPreview | None
    is_pinned: bool
    edited_at: datetime | None
    is_forwarded: bool
    reactions: list[ReactionView]
    mentions_me: bool
    is_deleted: bool  # tin đã thu hồi: chỉ còn người gửi và giờ gửi
    is_activity: bool  # dòng báo: `body_parts` là cả câu, không có gì để ghim, xóa hay thả cảm xúc
    is_about_expense: bool  # dòng báo làm số nợ của nhóm thay đổi
    expense_id: int | None  # hóa đơn hoặc lần trả nợ mà dòng báo nói tới, nếu chưa bị xóa
    # Tin mà dòng báo nói tới hoặc tin này trả lời; None khi người xem không đọc được tin đó
    about_message_id: int | None
    is_reply: bool
    quote: QuotedMessage | None


@dataclass(frozen=True)
class MessagePage:
    messages: list[MessageView]  # cũ nhất trước
    has_older: bool


@dataclass(frozen=True)
class MessageChanges:
    """Những gì đã đổi sau số thứ tự mà trình duyệt đang có; `revision` là số để hỏi lần sau."""

    new_messages: list[MessageView]
    changed_messages: list[
        MessageView
    ]  # tin đã có trên trang, vừa được sửa, thu hồi, đổi cảm xúc, ghim hoặc có thẻ xem trước
    revision: int


type MessageRow = tuple[GroupMessage, User, GroupImage]


def is_shared_with(user_id: int, group_id: int) -> ColumnElement[bool]:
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
        .where(GroupMessage.group_id == group_id, is_shared_with(user_id, group_id))
        .options(defer(cast(QueryableAttribute[bytes], GroupImage.content)))
    )


def split_body(
    text: str, emoji_by_code: dict[str, Emoji], mentioned: dict[int, str], viewer_id: int
) -> list[str | Emoji | Mention]:
    """Tách chữ của tin thành chữ thường, emoji và tên được nhắc. `mentioned` từ `list_mentions`."""
    parts: list[str | Emoji | Mention] = []
    for part in split_emoji(text, emoji_by_code):
        if isinstance(part, str):
            parts.extend(split_mentions(part, mentioned, viewer_id))
        else:
            parts.append(part)
    return parts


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


def _list_link_previews(session: Session, message_ids: list[int]) -> dict[int, LinkPreview]:
    """Thẻ xem trước theo id tin; nội dung ảnh để trình duyệt tải riêng."""
    rows = session.exec(
        select(GroupLinkPreview)
        .where(col(GroupLinkPreview.message_id).in_(message_ids))
        .options(defer(cast(QueryableAttribute[bytes], GroupLinkPreview.image)))
    ).all()
    return {
        row.message_id: LinkPreview(
            url=row.url,
            site_name=row.site_name,
            title=row.title,
            description=row.description,
            is_video=row.is_video,
            image_width=row.image_width,
            image_height=row.image_height,
        )
        for row in rows
        # Thiếu khóa giải mã thì đọc ra một câu thay thế chứ không phải link: ẩn thẻ
        if first_link(row.url)
    }


def _readable_messages(
    session: Session, user_id: int, group_id: int, message_ids: list[int]
) -> dict[int, tuple[GroupMessage, User]]:
    """Những tin trong `message_ids` mà người xem còn đọc được, kèm người gửi."""
    if not message_ids:
        return {}
    rows = session.exec(
        _select_messages(user_id, group_id).where(
            col(GroupMessage.id).in_(message_ids), col(GroupMessage.deleted_at).is_(None)
        )
    ).all()
    return {message.id: (message, author) for message, author, _ in rows}


def _message_views(
    session: Session, user_id: int, group_id: int, rows: Sequence[MessageRow]
) -> list[MessageView]:
    if not rows:
        return []
    emoji = list_emoji(session)
    emoji_by_code = {f":{item.name}:": item for item in emoji}
    reactions = _list_reactions(
        session, user_id, [message.id for message, *_ in rows], {item.name: item for item in emoji}
    )
    sentences = describe_activities(session, user_id, [row[:2] for row in rows])
    about_messages = _readable_messages(
        session,
        user_id,
        group_id,
        [message.about_message_id for message, *_ in rows if message.about_message_id],
    )
    mentions = list_mentions(session, [*(message.id for message, *_ in rows), *about_messages])
    link_previews = _list_link_previews(session, [message.id for message, *_ in rows])

    def text_parts(message: GroupMessage, text: str) -> list[str | Emoji | Mention]:
        return split_body(text, emoji_by_code, mentions.get(message.id, {}), user_id)

    def body_parts(message: GroupMessage) -> list[str | Emoji | Mention | Link]:
        if message.activity:
            return [*text_parts(message, sentences.get(message.id, message.body))]
        # Tách link trước, vì trong link có thể có @tên hoặc :tên:
        parts: list[str | Emoji | Mention | Link] = []
        for part in split_links(message.body):
            parts.extend(text_parts(message, part) if isinstance(part, str) else [part])
        return parts

    def quote(message: GroupMessage) -> QuotedMessage | None:
        if message.activity or message.about_message_id not in about_messages:
            return None
        original, author = about_messages[message.about_message_id]
        return QuotedMessage(
            original.id, body_parts(original), author.shown_name, is_mine=author.id == user_id
        )

    return [
        MessageView(
            id=message.id,
            body=message.body,
            body_parts=body_parts(message),
            author_id=author.id,
            author_name=author.shown_name,
            author_avatar_version=author.avatar_version,
            is_mine=author.id == user_id,
            sent_at=as_utc(message.created_at),
            image=MessageImage(image.id, image.width, image.height) if image else None,
            link_preview=link_previews.get(message.id),
            is_pinned=message.pinned_at is not None,
            edited_at=as_utc(message.edited_at) if message.edited_at else None,
            is_forwarded=message.is_forwarded,
            reactions=reactions.get(message.id, []),
            mentions_me=user_id in mentions.get(message.id, {}),
            is_deleted=message.deleted_at is not None,
            is_activity=message.activity is not None,
            is_about_expense=message.activity
            in (
                "expense_added",
                "expense_edited",
                "expense_deleted",
                "payment_undone",
                "payment_corrected",
                "debt_paid",
                "debt_received",
                "debts_offset",
            ),
            expense_id=message.expense_id,
            about_message_id=message.about_message_id
            if message.about_message_id in about_messages
            else None,
            is_reply=message.activity is None and message.about_message_id is not None,
            quote=quote(message),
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
        .where(limited_to)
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


def list_message_views(
    session: Session, user_id: int, group_id: int, message_ids: list[int]
) -> list[MessageView]:
    """Những tin trong `message_ids` mà người xem đọc được, mới nhất trước."""
    rows = session.exec(
        _select_messages(user_id, group_id)
        .where(col(GroupMessage.id).in_(message_ids), col(GroupMessage.deleted_at).is_(None))
        .order_by(col(GroupMessage.id).desc())
    ).all()
    return _message_views(session, user_id, group_id, rows)


def read_older_messages(
    session: Session, user_id: int, group_id: int, before_id: int
) -> MessagePage:
    get_group(session, user_id, group_id)
    return _message_page(session, user_id, group_id, col(GroupMessage.id) < before_id)


def list_changes(
    session: Session, user_id: int, group_id: int, after: int
) -> MessageChanges | None:
    """Tin mới, tin vừa đổi hoặc bị thu hồi sau số thứ tự `after`; None là không có gì mới.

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
    views = _message_views(session, user_id, group_id, rows)
    new_ids = {message.id for message, *_ in rows if message.created_revision > after}
    changes = MessageChanges(
        # Tin mới mà đã kịp đổi thì có số thứ tự sau, nhưng vẫn phải đứng đúng chỗ lúc gửi
        new_messages=sorted(
            (view for view in views if view.id in new_ids), key=lambda view: view.id
        ),
        changed_messages=[view for view in views if view.id not in new_ids],
        revision=latest_revision,
    )
    _mark_read(session, user_id, group_id, latest_revision)
    return changes


def _is_too_fast(session: Session, user_id: int, now: datetime) -> bool:
    """Đã gửi, ghim, bỏ ghim, đổi tên và đổi ảnh nhóm đủ 20 lần trong một phút."""
    sent_last_minute = session.exec(
        select(func.count()).where(
            GroupMessage.user_id == user_id,
            col(GroupMessage.created_at) > now - timedelta(minutes=1),
            or_(
                col(GroupMessage.activity).is_(None),
                col(GroupMessage.activity).in_(
                    [
                        "message_pinned",
                        "message_unpinned",
                        "group_renamed",
                        "avatar_changed",
                        "avatar_removed",
                    ]
                ),
            ),
        )
    ).one()
    return sent_last_minute >= 20


def _block_problem(session: Session, user_id: int, group: UserGroup) -> str | None:
    """Lý do không gửi hay đổi gì được trong chat riêng này; None là không ai chặn ai.

    Nhóm có đông người nên không bị ảnh hưởng (ADR-0051).
    """
    status = block_status(session, user_id, group.direct_key) if group.direct_key else "none"
    if status == "by_me":
        return "Bạn đã chặn người này. Bỏ chặn thì mới nhắn tiếp được"
    return "Bạn không nhắn được cho người này" if status == "by_them" else None


def _clean_body(body: str) -> str:
    # Trình duyệt gửi xuống dòng thành \r\n; Postgres không lưu được ký tự \0
    return unicodedata.normalize("NFC", body.replace("\r\n", "\n").replace("\0", "").strip())


def _find_mentioned(
    session: Session, user_id: int, group: UserGroup, body: str, original: GroupMessage | None
) -> dict[int, str]:
    """Người được nhắc trong tin: bằng "@tên", hoặc vì tin này trả lời tin `original` của họ."""
    if group.direct_key is not None or ("@" not in body and original is None):
        return {}
    others = {
        member.user_id: member.name
        for member in list_members(session, user_id, group.id)
        if member.user_id != user_id
    }
    # Link của mạng xã hội hay có @tên trong địa chỉ, đó không phải là nhắc ai
    mentioned = find_mentions(without_links(body), others)
    if original is not None and original.user_id in others:
        mentioned.setdefault(original.user_id, others[original.user_id])
    return mentioned


def send_message(
    session: Session,
    user_id: int,
    group_id: int,
    body: str,
    image_file: bytes | None = None,
    reply_to_id: int | None = None,
    now: datetime | None = None,
) -> GroupMessage:
    """Gửi một tin có chữ, có ảnh, hoặc cả hai; `reply_to_id` là tin đang được trả lời.

    Trong nhóm, "@tên" nhắc người có tên đó, và trả lời một tin cũng là nhắc người viết tin đó.
    """
    now = now or utc_now()
    body = _clean_body(body)
    get_group(session, user_id, group_id)
    if not body and image_file is None:
        raise MessageNotSentError("Bạn chưa viết gì")
    if len(body) > 2000:
        raise MessageNotSentError(f"Tin dài {len(body)} ký tự, tối đa 2.000 ký tự")
    if _is_too_fast(session, user_id, now):
        raise MessageNotSentError("Bạn gửi hơi nhanh. Hãy chờ một phút rồi gửi tiếp")
    # Xử lý ảnh trước khi khóa nhóm: việc này lâu, người khác vẫn phải nhắn tin được
    try:
        image = prepare_group_image(image_file) if image_file is not None else None
    except InvalidPictureError as error:
        raise MessageNotSentError(str(error)) from error

    group = get_group(session, user_id, group_id, for_update=True)
    if problem := _block_problem(session, user_id, group):
        raise MessageNotSentError(problem)
    if image and (problem := _image_storage_problem(session, user_id, len(image.content))):
        raise MessageNotSentError(problem)
    original = None
    if reply_to_id is not None:
        try:
            original = get_message(session, user_id, group_id, reply_to_id)
        except MessageNotFoundError as error:
            raise MessageNotSentError(
                "Tin bạn đang trả lời không còn nữa. Hãy bỏ phần trả lời rồi gửi lại"
            ) from error
    group.last_revision += 1
    message = GroupMessage(
        user_id=user_id,
        group_id=group_id,
        body=body,
        about_message_id=reply_to_id,
        created_revision=group.last_revision,
        changed_revision=group.last_revision,
        created_at=now,
    )
    session.add_all([group, message])
    session.flush()  # để có message.id
    session.add_all(
        GroupMessageMention(message_id=message.id, user_id=mentioned_id, name=name)
        for mentioned_id, name in _find_mentioned(session, user_id, group, body, original).items()
    )
    if image is not None:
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


def _get_own_message(
    session: Session, user_id: int, group_id: int, message_id: int
) -> GroupMessage:
    """Tin của người khác thì coi như không tìm thấy."""
    message = get_message(session, user_id, group_id, message_id)
    if message.user_id != user_id:
        raise MessageNotFoundError
    return message


def edit_message(
    session: Session,
    user_id: int,
    group_id: int,
    message_id: int,
    body: str,
    now: datetime | None = None,
) -> bool:
    """Người gửi thay chữ của tin; nội dung cũ mất hẳn. Trả True khi link có thẻ xem trước đã đổi.

    Ai được nhắc tên thì tìm lại theo chữ mới, nhưng không gửi thêm thông báo ngoài trang.
    """
    now = now or utc_now()
    body = _clean_body(body)
    group = get_group(session, user_id, group_id, for_update=True)
    message = _get_own_message(session, user_id, group_id, message_id)
    if problem := _block_problem(session, user_id, group):
        raise MessageNotEditedError(problem)
    if message.is_forwarded:
        raise MessageNotEditedError("Tin chuyển tiếp thì không sửa được")
    if len(body) > 2000:
        raise MessageNotEditedError(f"Tin dài {len(body)} ký tự, tối đa 2.000 ký tự")
    has_image = session.exec(select(GroupImage.id).where(GroupImage.message_id == message.id))
    if not body and has_image.first() is None:
        raise MessageNotEditedError("Tin không được để trống. Muốn bỏ tin này thì hãy xóa")
    if body == message.body:
        return False
    edited_last_minute = session.exec(
        select(func.count()).where(
            GroupMessage.user_id == user_id,
            col(GroupMessage.edited_at) > now - timedelta(minutes=1),
        )
    ).one()
    if edited_last_minute >= 20:
        raise MessageNotEditedError("Bạn sửa hơi nhanh. Hãy chờ một phút rồi sửa tiếp")

    original = (
        _readable_messages(session, user_id, group_id, [message.about_message_id])
        if message.about_message_id
        else {}
    )
    mentioned = _find_mentioned(
        session, user_id, group, body, next((found for found, _ in original.values()), None)
    )
    # Người đã đổi tên hoặc rời nhóm từ lúc gửi: tên cũ còn trong chữ thì vẫn là nhắc họ
    old_names = list_mentions(session, [message.id]).get(message.id, {})
    mentioned = {**mentioned, **find_mentions(without_links(body), old_names)}
    session.exec(
        delete(GroupMessageMention).where(col(GroupMessageMention.message_id) == message.id)
    )
    session.add_all(
        GroupMessageMention(message_id=message.id, user_id=mentioned_id, name=name)
        for mentioned_id, name in mentioned.items()
    )
    old_link, new_link = first_link(message.body), first_link(body)
    has_new_link = (old_link and old_link.url) != (new_link and new_link.url)
    if has_new_link:
        session.exec(delete(GroupLinkPreview).where(col(GroupLinkPreview.message_id) == message.id))
    message.body = body
    message.edited_at = now
    group.last_revision += 1
    message.changed_revision = group.last_revision
    session.add_all([group, message])
    session.commit()
    return has_new_link


def forward_message(
    session: Session,
    user_id: int,
    group_id: int,
    message_id: int,
    to_group_id: int,
    now: datetime | None = None,
) -> GroupMessage:
    """Gửi lại chữ, ảnh và thẻ xem trước của một tin đọc được tới một cuộc trò chuyện của mình.

    Tin mới không nói ai viết tin gốc, và "@tên" trong đó không nhắc ai ở nơi nhận.
    """
    now = now or utc_now()
    get_group(session, user_id, group_id)
    source = get_message(session, user_id, group_id, message_id)
    to_group = get_group(session, user_id, to_group_id, for_update=True)
    if problem := _block_problem(session, user_id, to_group):
        raise MessageNotSentError(problem)
    if _is_too_fast(session, user_id, now):
        raise MessageNotSentError("Bạn gửi hơi nhanh. Hãy chờ một phút rồi chuyển tiếp")
    image = session.exec(select(GroupImage).where(GroupImage.message_id == source.id)).first()
    preview = session.exec(
        select(GroupLinkPreview).where(GroupLinkPreview.message_id == source.id)
    ).first()
    added_bytes = (image.byte_size if image else 0) + (preview.byte_size if preview else 0)
    if added_bytes and (problem := _image_storage_problem(session, user_id, added_bytes)):
        raise MessageNotSentError(problem)
    to_group.last_revision += 1
    message = GroupMessage(
        user_id=user_id,
        group_id=to_group_id,
        body=source.body,
        is_forwarded=True,
        created_revision=to_group.last_revision,
        changed_revision=to_group.last_revision,
        created_at=now,
    )
    session.add_all([to_group, message])
    session.flush()  # để có message.id
    if image:
        session.add(
            GroupImage(
                user_id=user_id,
                message_id=message.id,
                content=image.content,
                content_type=image.content_type,
                byte_size=image.byte_size,
                width=image.width,
                height=image.height,
            )
        )
    if preview:
        session.add(
            GroupLinkPreview(
                user_id=user_id,
                message_id=message.id,
                url=preview.url,
                site_name=preview.site_name,
                title=preview.title,
                description=preview.description,
                is_video=preview.is_video,
                image=preview.image,
                byte_size=preview.byte_size,
                image_width=preview.image_width,
                image_height=preview.image_height,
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
            is_shared_with(user_id, group_id),
        )
    ).first()
    if image is None:
        raise MessageNotFoundError
    return image


def save_link_preview(
    session: Session, user_id: int, group_id: int, message_id: int, url: str, preview: PagePreview
) -> None:
    """Gắn thẻ xem trước vào tin mình đã gửi; các trang đang mở nhận nó ở lần hỏi tin mới kế tiếp.

    Hết chỗ lưu ảnh thì thẻ không có ảnh.
    """
    group = get_group(session, user_id, group_id, for_update=True)
    message = _get_own_message(session, user_id, group_id, message_id)
    # Tin vừa được sửa trong lúc tải trang ngoài: thẻ của link cũ không còn đúng nữa
    link = first_link(message.body)
    if link is None or link.url != url:
        raise MessageNotFoundError
    session.exec(delete(GroupLinkPreview).where(col(GroupLinkPreview.message_id) == message.id))
    image = preview.image
    if image and _image_storage_problem(session, user_id, len(image.content)):
        image = None
    session.add(
        GroupLinkPreview(
            user_id=user_id,
            message_id=message.id,
            url=url,
            site_name=preview.site_name,
            title=preview.title,
            description=preview.description,
            is_video=preview.is_video,
            image=image.content if image else b"",
            byte_size=len(image.content) if image else 0,
            image_width=image.width if image else 0,
            image_height=image.height if image else 0,
        )
    )
    group.last_revision += 1
    message.changed_revision = group.last_revision
    session.add_all([group, message])
    session.commit()


def get_link_image(session: Session, user_id: int, group_id: int, message_id: int) -> bytes:
    """Ảnh WebP trong thẻ xem trước của một tin."""
    get_group(session, user_id, group_id)
    message = get_message(session, user_id, group_id, message_id)
    image = session.exec(
        select(GroupLinkPreview.image).where(GroupLinkPreview.message_id == message.id)
    ).first()
    if not image:
        raise MessageNotFoundError
    return image


def get_message(session: Session, user_id: int, group_id: int, message_id: int) -> GroupMessage:
    """Một tin đọc được; dòng báo thì coi như không tìm thấy."""
    message = session.exec(
        select(GroupMessage).where(
            GroupMessage.id == message_id,
            GroupMessage.group_id == group_id,
            col(GroupMessage.deleted_at).is_(None),
            col(GroupMessage.activity).is_(None),
            is_shared_with(user_id, group_id),
        )
    ).first()
    if message is None:
        raise MessageNotFoundError
    return message


def get_message_view(
    session: Session, user_id: int, group_id: int, message_id: int
) -> MessageView | None:
    """Tin sắp được trả lời, None khi người này không đọc được tin đó."""
    get_group(session, user_id, group_id)
    rows = session.exec(
        _select_messages(user_id, group_id).where(
            GroupMessage.id == message_id,
            col(GroupMessage.deleted_at).is_(None),
            col(GroupMessage.activity).is_(None),
        )
    ).all()
    views = _message_views(session, user_id, group_id, rows)
    return views[0] if views else None


def list_pinned_messages(session: Session, user_id: int, group_id: int) -> list[MessageView]:
    """Tin đang được ghim mà user đọc được, ghim sau cùng đứng trước."""
    get_group(session, user_id, group_id)
    rows = session.exec(
        _select_messages(user_id, group_id)
        .where(col(GroupMessage.pinned_at).is_not(None))
        .order_by(col(GroupMessage.pinned_at).desc())
    ).all()
    return _message_views(session, user_id, group_id, rows)


def toggle_pin(
    session: Session, user_id: int, group_id: int, message_id: int, now: datetime | None = None
) -> None:
    """Ghim một tin, hoặc bỏ ghim nếu tin đang được ghim. Thành viên nào cũng làm được."""
    now = now or utc_now()
    group = get_group(session, user_id, group_id, for_update=True)
    message = get_message(session, user_id, group_id, message_id)
    if problem := _block_problem(session, user_id, group):
        raise MessageNotPinnedError(problem)
    if _is_too_fast(session, user_id, now):
        raise MessageNotPinnedError("Bạn thao tác hơi nhanh. Hãy chờ một phút rồi thử lại")
    if message.pinned_at is None:
        pinned_count = session.exec(
            select(func.count()).where(
                GroupMessage.group_id == group_id, col(GroupMessage.pinned_at).is_not(None)
            )
        ).one()
        if pinned_count >= 20:
            raise MessageNotPinnedError("Đã ghim 20 tin, là mức tối đa. Hãy bỏ ghim bớt")
    message.pinned_at = now if message.pinned_at is None else None
    group.last_revision += 1
    message.changed_revision = group.last_revision
    session.add_all([group, message])
    record_activity(
        session,
        group,
        user_id,
        "message_pinned" if message.pinned_at else "message_unpinned",
        about_message_id=message.id,
        now=now,
    )
    session.commit()


def toggle_reaction(
    session: Session, user_id: int, group_id: int, message_id: int, emoji_name: str
) -> MessageView:
    """Thả một emoji vào tin, hoặc bỏ nếu mình đã thả emoji đó. Trả tin sau khi đổi."""
    group = get_group(session, user_id, group_id, for_update=True)
    message = get_message(session, user_id, group_id, message_id)
    if problem := _block_problem(session, user_id, group):
        raise DirectChatBlockedError(problem)
    if all(emoji.name != emoji_name for emoji in list_emoji(session)):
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
) -> MessageView:
    """Người gửi xóa tin của mình, trả ô thu hồi thay chỗ tin đó. Tin của người khác thì coi như
    không tìm thấy."""
    delete_messages(session, user_id, group_id, [message_id], now)
    rows = session.exec(
        _select_messages(user_id, group_id).where(GroupMessage.id == message_id)
    ).all()
    return _message_views(session, user_id, group_id, rows)[0]


def delete_messages(
    session: Session,
    user_id: int,
    group_id: int,
    message_ids: list[int],
    now: datetime | None = None,
) -> None:
    """Người gửi xóa nhiều tin của mình một lần; mỗi tin để lại một ô thu hồi.

    Tin của người khác hoặc vừa bị xóa ở nơi khác thì bỏ qua; không còn tin nào thì là không tìm
    thấy.
    """
    now = now or utc_now()
    group = get_group(session, user_id, group_id, for_update=True)
    messages = session.exec(
        select(GroupMessage)
        .where(
            col(GroupMessage.id).in_(message_ids),
            GroupMessage.group_id == group_id,
            GroupMessage.user_id == user_id,
            col(GroupMessage.deleted_at).is_(None),
            col(GroupMessage.activity).is_(None),
            is_shared_with(user_id, group_id),
        )
        .order_by(col(GroupMessage.id))
    ).all()
    if not messages:
        raise MessageNotFoundError
    for message in messages:
        group.last_revision += 1
        message.body = ""
        message.deleted_at = now
        message.pinned_at = None
        message.changed_revision = group.last_revision
    session.add_all([group, *messages])
    deleted_ids = [message.id for message in messages]
    session.exec(delete(GroupImage).where(col(GroupImage.message_id).in_(deleted_ids)))
    session.exec(delete(GroupLinkPreview).where(col(GroupLinkPreview.message_id).in_(deleted_ids)))
    session.exec(delete(MessageReaction).where(col(MessageReaction.message_id).in_(deleted_ids)))
    session.exec(
        delete(GroupMessageMention).where(col(GroupMessageMention.message_id).in_(deleted_ids))
    )
    session.commit()
