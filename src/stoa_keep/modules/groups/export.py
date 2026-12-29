"""Phần nhóm và chat trong file xuất dữ liệu (CORE-04), đăng ký trong main.py.

Chỉ xuất những gì chính user này viết, gửi, trả hoặc có phần. Tin, ảnh và tên của thành viên khác
không có trong file; ngoại lệ là tên cuộc chat riêng, tên bạn bè và tên người mình đã chặn
(ADR-0024, ADR-0034, ADR-0051).
"""

from collections.abc import Iterator

from sqlmodel import Session, col, or_, select

from stoa_keep.core.data_export import ExportRow, ExportTable
from stoa_keep.core.money import Money, format_plain_amount
from stoa_keep.core.users import User
from stoa_keep.modules.groups.conversations import list_conversations
from stoa_keep.modules.groups.models import (
    Friendship,
    GroupAvatar,
    GroupExpense,
    GroupExpenseShare,
    GroupImage,
    GroupMembership,
    GroupMessage,
    SharedEmoji,
    UserBlock,
)


def _conversation_names(session: Session, user: User) -> dict[int, str]:
    """Nhóm đã rời thì không có ở đây: tên có thể đã đổi sau khi user này rời đi."""
    return {item.id: item.name for item in list_conversations(session, user.id)}


def _image_path(folder: str, image_id: int, content_type: str) -> str:
    return f"anh/{folder}/{image_id}.{content_type.removeprefix('image/')}"


def _conversation_rows(session: Session, user: User) -> Iterator[ExportRow]:
    joined_at = dict(
        session.exec(
            select(GroupMembership.group_id, GroupMembership.created_at).where(
                GroupMembership.user_id == user.id
            )
        ).all()
    )
    # Hàm này bỏ qua chat riêng chưa có tin, để không lộ rằng ai đó vừa mở cuộc trò chuyện
    own_avatars = set(
        session.exec(select(GroupAvatar.group_id).where(GroupAvatar.user_id == user.id)).all()
    )
    for item in list_conversations(session, user.id):
        avatar_file = _image_path("nhom", item.id, "image/webp") if item.id in own_avatars else None
        yield item.name, item.is_direct, item.is_favorite, joined_at[item.id], avatar_file


def _group_avatars(session: Session, user: User) -> Iterator[tuple[str, bytes]]:
    """Ảnh nhóm do chính user này đặt, ở những nhóm họ còn tham gia."""
    rows = session.exec(
        select(GroupAvatar.group_id, GroupAvatar.image)
        .join(GroupMembership, col(GroupMembership.group_id) == col(GroupAvatar.group_id))
        .where(GroupAvatar.user_id == user.id, GroupMembership.user_id == user.id)
    )
    for group_id, image in rows:
        yield _image_path("nhom", group_id, "image/webp"), image


def _message_rows(session: Session, user: User) -> Iterator[ExportRow]:
    names = _conversation_names(session, user)
    rows = session.exec(
        select(GroupMessage, GroupImage.id, GroupImage.content_type)
        .outerjoin(GroupImage, col(GroupImage.message_id) == col(GroupMessage.id))
        .where(
            GroupMessage.user_id == user.id,
            col(GroupMessage.deleted_at).is_(None),
            col(GroupMessage.activity).is_(None),
        )
        .order_by(col(GroupMessage.id))
        .execution_options(yield_per=500)
    )
    for message, image_id, content_type in rows:
        image_file = _image_path("tin-nhan", image_id, content_type) if image_id else None
        yield names.get(message.group_id), message.created_at, message.body, image_file


def _message_images(session: Session, user: User) -> Iterator[tuple[str, bytes]]:
    # Lấy danh sách trước rồi đọc từng ảnh, để trong bộ nhớ chỉ có một ảnh
    for image_id in session.exec(select(GroupImage.id).where(GroupImage.user_id == user.id)).all():
        content, content_type = session.exec(
            select(GroupImage.content, GroupImage.content_type).where(GroupImage.id == image_id)
        ).one()
        yield _image_path("tin-nhan", image_id, content_type), content


def _emoji_rows(session: Session, user: User) -> Iterator[ExportRow]:
    rows = session.exec(
        select(SharedEmoji.name, SharedEmoji.id, SharedEmoji.content_type)
        .where(SharedEmoji.added_by == user.id)
        .order_by(col(SharedEmoji.id))
    )
    for name, emoji_id, content_type in rows:
        yield name, _image_path("emoji", emoji_id, content_type)


def _emoji_images(session: Session, user: User) -> Iterator[tuple[str, bytes]]:
    emoji_ids = select(SharedEmoji.id).where(SharedEmoji.added_by == user.id)
    for emoji_id in session.exec(emoji_ids).all():
        content, content_type = session.exec(
            select(SharedEmoji.content, SharedEmoji.content_type).where(SharedEmoji.id == emoji_id)
        ).one()
        yield _image_path("emoji", emoji_id, content_type), content


def _group_expense_rows(session: Session, user: User) -> Iterator[ExportRow]:
    names = _conversation_names(session, user)
    rows = session.exec(
        select(GroupExpense, GroupExpenseShare.amount_minor)
        .outerjoin(
            GroupExpenseShare,
            (col(GroupExpenseShare.expense_id) == col(GroupExpense.id))
            & (col(GroupExpenseShare.user_id) == user.id),
        )
        .where(or_(GroupExpense.user_id == user.id, col(GroupExpenseShare.id).is_not(None)))
        .order_by(col(GroupExpense.id))
        .execution_options(yield_per=500)
    )
    for expense, own_share in rows:
        yield (
            names.get(expense.group_id),
            expense.spent_on,
            expense.description,
            format_plain_amount(Money(expense.amount_minor, expense.currency)),
            expense.currency,
            expense.user_id == user.id,
            format_plain_amount(Money(own_share or 0, expense.currency)),
            expense.is_settlement,
        )


def _friend_rows(session: Session, user: User) -> Iterator[ExportRow]:
    rows = session.exec(
        select(Friendship, User)
        .join(
            User,
            col(User.id).in_([col(Friendship.user_id), col(Friendship.receiver_id)])
            & (col(User.id) != user.id),
        )
        .where(or_(Friendship.user_id == user.id, Friendship.receiver_id == user.id))
        .order_by(col(Friendship.id))
    )
    for friendship, other in rows:
        yield (
            other.shown_name,
            friendship.user_id == user.id,
            friendship.created_at,
            friendship.accepted_at,
        )


def _blocked_rows(session: Session, user: User) -> Iterator[ExportRow]:
    rows = session.exec(
        select(User, UserBlock.created_at)
        .join(UserBlock, col(UserBlock.blocked_user_id) == col(User.id))
        .where(UserBlock.user_id == user.id)
        .order_by(col(UserBlock.id))
    )
    for person, blocked_at in rows:
        yield person.shown_name, blocked_at


EXPORT_TABLES = (
    ExportTable(
        name="friends",
        csv_name="ban-be",
        columns={
            "name": "Tên",
            "is_requested_by_me": "Tôi gửi lời mời",
            "requested_at": "Mời lúc",
            "accepted_at": "Đồng ý lúc",
        },
        rows=_friend_rows,
    ),
    ExportTable(
        name="blocked_people",
        csv_name="nguoi-da-chan",
        columns={"name": "Tên", "blocked_at": "Chặn lúc"},
        rows=_blocked_rows,
    ),
    ExportTable(
        name="conversations",
        csv_name="nhom-va-chat-rieng",
        columns={
            "name": "Tên",
            "is_direct": "Chat riêng",
            "is_favorite": "Yêu thích",
            "joined_at": "Tham gia lúc",
            "own_avatar_file": "File ảnh nhóm tôi đặt",
        },
        rows=_conversation_rows,
        files=_group_avatars,
    ),
    ExportTable(
        name="sent_messages",
        csv_name="tin-nhan-da-gui",
        columns={
            "conversation": "Nhóm hoặc chat riêng",
            "sent_at": "Gửi lúc",
            "body": "Nội dung",
            "image_file": "File ảnh",
        },
        rows=_message_rows,
        files=_message_images,
    ),
    ExportTable(
        name="added_emoji",
        csv_name="emoji-da-them",
        columns={"name": "Tên emoji", "image_file": "File ảnh"},
        rows=_emoji_rows,
        files=_emoji_images,
    ),
    ExportTable(
        name="group_expenses",
        csv_name="chi-tieu-nhom",
        columns={
            "conversation": "Nhóm",
            "spent_on": "Ngày",
            "description": "Nội dung",
            "amount": "Tổng số tiền",
            "currency": "Loại tiền",
            "is_paid_by_me": "Tôi trả",
            "own_share": "Phần của tôi",
            "is_settlement": "Là lần trả nợ",
        },
        rows=_group_expense_rows,
    ),
)
