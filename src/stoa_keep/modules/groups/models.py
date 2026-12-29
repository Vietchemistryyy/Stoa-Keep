"""Bảng của module nhóm. Chỉ code trong `modules/groups/` được đọc, ghi bảng này.

Đây là dữ liệu dùng chung đầu tiên của app: quyền đọc đi theo `group_membership`, không theo
`user_id` của từng dòng (ADR-0016).
"""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    UniqueConstraint,
    false,
    true,
)
from sqlmodel import Field

from stoa_keep.core.db import BigIntegerId, TimestampedModel, id_field, user_id_field
from stoa_keep.core.encryption import EncryptedBytes, EncryptedText


def pair_key_for(user_id: int, other_user_id: int) -> str:
    """Hai `user.id`, số nhỏ trước, dạng "3-17": cùng một chuỗi dù ai là người bấm."""
    return "-".join(map(str, sorted((user_id, other_user_id))))


class UserGroup(TimestampedModel, table=True):
    """Một nhóm, hoặc một cuộc chat riêng giữa hai người khi có `direct_key`.

    Tên bảng không phải `group` vì đó là từ khóa của SQL.
    """

    __tablename__ = "user_group"
    __table_args__ = (Index("user_group_direct_key_idx", "direct_key", unique=True),)

    id: int = id_field()
    name: str = Field(max_length=60, nullable=False)
    # Tăng một mỗi khi có tin được gửi hoặc bị xóa. Trình duyệt chỉ cần nhớ số này để hỏi "sau đó
    # có gì mới". Tăng trong lúc khóa dòng của nhóm nên không sót tin khi hai người gửi cùng lúc
    last_revision: int = Field(default=0, nullable=False, sa_type=BigInteger)
    # Lấy từ `pair_key_for`: mỗi cặp chỉ có một cuộc chat riêng
    direct_key: str | None = Field(default=None, max_length=41)


class Friendship(TimestampedModel, table=True):
    """Lời mời kết bạn, và là quan hệ bạn bè khi có `accepted_at`; `user_id` là người gửi.

    Từ chối, rút lời mời hay hủy kết bạn thì xóa dòng này (ADR-0034).
    """

    __tablename__ = "friendship"
    __table_args__ = (
        UniqueConstraint("pair_key", name="friendship_pair_key_key"),
        Index("friendship_user_id_idx", "user_id"),
        Index("friendship_receiver_id_idx", "receiver_id"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    receiver_id: int = user_id_field()
    # Như `UserGroup.direct_key`: hai người mời nhau cùng lúc cũng chỉ có một dòng
    pair_key: str = Field(max_length=41, nullable=False)
    accepted_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class UserBlock(TimestampedModel, table=True):
    """`user_id` đã chặn `blocked_user_id`. Hai người chặn nhau thì có hai dòng (ADR-0051)."""

    __tablename__ = "user_block"
    __table_args__ = (
        UniqueConstraint("pair_key", "user_id", name="user_block_pair_key_user_id_key"),
        Index("user_block_user_id_idx", "user_id"),
        Index("user_block_blocked_user_id_idx", "blocked_user_id"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    blocked_user_id: int = user_id_field()
    # Cùng dạng với `UserGroup.direct_key` và `Friendship.pair_key`, để tìm được cả hai chiều chặn
    pair_key: str = Field(max_length=41, nullable=False)


class GroupMembership(TimestampedModel, table=True):
    """Một người trong một nhóm.

    Trưởng nhóm là người có `is_lead`; chưa trao vai trò cho ai thì là người vào sớm nhất, tức là có
    `id` nhỏ nhất (ADR-0030).
    """

    __tablename__ = "group_membership"
    __table_args__ = (
        UniqueConstraint("user_id", "group_id", name="group_membership_user_id_group_id_key"),
        Index("group_membership_group_id_idx", "group_id"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    group_id: int = Field(
        foreign_key="user_group.id", ondelete="CASCADE", nullable=False, sa_type=BigIntegerId
    )
    last_read_revision: int = Field(default=0, nullable=False, sa_type=BigInteger)
    # Tin có `created_revision` từ số này trở xuống là tin cũ không được chia sẻ cho người này
    hidden_up_to_revision: int = Field(
        default=0, nullable=False, sa_type=BigInteger, sa_column_kwargs={"server_default": "0"}
    )
    is_favorite: bool = Field(
        default=False, nullable=False, sa_column_kwargs={"server_default": false()}
    )
    # Không bật thông báo ra ngoài trang tới khi tự bật lại; tin vẫn được đếm là chưa đọc
    is_muted: bool = Field(
        default=False, nullable=False, sa_column_kwargs={"server_default": false()}
    )
    # Như `is_muted` nhưng tự hết vào lúc này (ADR-0045)
    muted_until: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    # Được trưởng nhóm trước trao vai trò; mỗi nhóm có nhiều nhất một người
    is_lead: bool = Field(
        default=False, nullable=False, sa_column_kwargs={"server_default": false()}
    )
    # Lần gần nhất người này mở cuộc trò chuyện, để trang Chat mở lại đúng cuộc đó trên máy tính
    last_opened_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    # Lần gần nhất người này nhắc những người đang nợ mình trong nhóm (ADR-0047)
    debts_reminded_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class GroupMessage(TimestampedModel, table=True):
    """Một tin nhắn; `user_id` là người gửi. Có `activity` thì là dòng báo, `user_id` là người làm.

    Xóa tin thì nội dung mất hẳn, dòng trống ở lại để hiện thành ô "Tin nhắn đã thu hồi".
    """

    __tablename__ = "group_message"
    __table_args__ = (
        UniqueConstraint(
            "group_id", "changed_revision", name="group_message_group_id_changed_revision_key"
        ),
        Index("group_message_user_id_created_at_idx", "user_id", "created_at"),
        Index("group_message_expense_id_idx", "expense_id"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    group_id: int = Field(
        foreign_key="user_group.id", ondelete="CASCADE", nullable=False, sa_type=BigIntegerId
    )
    body: str = Field(sa_type=EncryptedText, nullable=False)
    created_revision: int = Field(nullable=False, sa_type=BigInteger)
    changed_revision: int = Field(nullable=False, sa_type=BigInteger)
    deleted_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    pinned_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    # Chỉ giữ lúc sửa gần nhất, không giữ nội dung cũ (ADR-0041)
    edited_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    is_forwarded: bool = Field(
        default=False, nullable=False, sa_column_kwargs={"server_default": false()}
    )
    # Một `ActivityKind` của activity.py; None là tin thường
    activity: str | None = Field(default=None, max_length=20)
    # Tin vừa được ghim, hoặc tin mà tin này trả lời. Không có khóa ngoại: tin đó mất thì chỉ mất
    # đường dẫn và đoạn trích
    about_message_id: int | None = Field(default=None, sa_type=BigIntegerId)
    # Hóa đơn hoặc lần trả nợ mà dòng báo này mở ra được, cũng không có khóa ngoại. Khoản bị xóa
    # thì còn lại câu báo
    expense_id: int | None = Field(default=None, sa_type=BigIntegerId)


class GroupActivityPerson(TimestampedModel, table=True):
    """Một người được nhắc tới trong dòng báo, ví dụ người vừa được thêm vào nhóm.

    Lưu tài khoản thay vì tên, để đổi tên thì câu theo tên mới, xóa tài khoản thì tên mất hẳn.
    """

    __tablename__ = "group_activity_person"
    __table_args__ = (
        UniqueConstraint(
            "message_id", "user_id", name="group_activity_person_message_id_user_id_key"
        ),
        Index("group_activity_person_user_id_idx", "user_id"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    message_id: int = Field(
        foreign_key="group_message.id", ondelete="CASCADE", nullable=False, sa_type=BigIntegerId
    )


class GroupMessageMention(TimestampedModel, table=True):
    """Một người được nhắc tên trong một tin. `name` là tên lúc nhắc, để tô đúng chữ đó."""

    __tablename__ = "group_message_mention"
    __table_args__ = (
        UniqueConstraint(
            "message_id", "user_id", name="group_message_mention_message_id_user_id_key"
        ),
        Index("group_message_mention_user_id_idx", "user_id"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    message_id: int = Field(
        foreign_key="group_message.id", ondelete="CASCADE", nullable=False, sa_type=BigIntegerId
    )
    name: str = Field(max_length=255, nullable=False)


class GroupImage(TimestampedModel, table=True):
    """Ảnh của một tin nhắn, lưu ngay trong database (ADR-0017).

    Tách khỏi `group_message` để đọc danh sách tin không phải đọc theo nội dung ảnh.
    """

    __tablename__ = "group_image"
    __table_args__ = (
        UniqueConstraint("message_id", name="group_image_message_id_key"),
        Index("group_image_user_id_idx", "user_id"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    message_id: int = Field(
        foreign_key="group_message.id", ondelete="CASCADE", nullable=False, sa_type=BigIntegerId
    )
    content: bytes = Field(sa_type=EncryptedBytes, nullable=False)
    content_type: str = Field(sa_type=String(20), nullable=False)
    byte_size: int = Field(nullable=False)
    width: int = Field(nullable=False)
    height: int = Field(nullable=False)


class GroupLinkPreview(TimestampedModel, table=True):
    """Thẻ xem trước của link đầu tiên trong một tin (ADR-0037); `user_id` là người gửi tin.

    Thẻ cho biết link nào đã được gửi, nên chữ và ảnh đều được mã hóa như chính tin đó.
    """

    __tablename__ = "group_link_preview"
    __table_args__ = (
        UniqueConstraint("message_id", name="group_link_preview_message_id_key"),
        Index("group_link_preview_user_id_idx", "user_id"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    message_id: int = Field(
        foreign_key="group_message.id", ondelete="CASCADE", nullable=False, sa_type=BigIntegerId
    )
    url: str = Field(sa_type=EncryptedText, nullable=False)
    site_name: str = Field(sa_type=EncryptedText, nullable=False)
    title: str = Field(sa_type=EncryptedText, nullable=False)
    description: str = Field(sa_type=EncryptedText, nullable=False)
    is_video: bool = Field(nullable=False)
    # Ảnh luôn là WebP. Trang không có ảnh thì nội dung rỗng và các số bên dưới là 0
    image: bytes = Field(sa_type=EncryptedBytes, nullable=False)
    byte_size: int = Field(nullable=False)
    image_width: int = Field(nullable=False)
    image_height: int = Field(nullable=False)


class GroupAvatar(TimestampedModel, table=True):
    """Ảnh đại diện của nhóm; `user_id` là người đặt, xóa tài khoản đó thì ảnh mất theo.

    Tách khỏi `user_group` để đọc danh sách nhóm không phải đọc theo nội dung ảnh.
    """

    __tablename__ = "group_avatar"
    __table_args__ = (Index("group_avatar_user_id_idx", "user_id"),)

    group_id: int = Field(
        sa_column=Column(
            BigIntegerId,
            ForeignKey("user_group.id", ondelete="CASCADE"),
            primary_key=True,
            autoincrement=False,
        )
    )
    user_id: int = user_id_field()
    # Mã SHA-256 của ảnh, là một phần địa chỉ ảnh
    version: str = Field(max_length=64, nullable=False)
    image: bytes = Field(sa_type=LargeBinary, nullable=False)


class GroupEmoji(TimestampedModel, table=True):
    """Bảng cũ, app không còn đọc: emoji đã chuyển sang `SharedEmoji` (ADR-0040).

    Còn giữ để bản app trước chạy được khi rollback. Xóa bảng này ở một migration sau.
    """

    __tablename__ = "group_emoji"
    __table_args__ = (
        UniqueConstraint("group_id", "name", name="group_emoji_group_id_name_key"),
        Index("group_emoji_user_id_idx", "user_id"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    group_id: int = Field(
        foreign_key="user_group.id", ondelete="CASCADE", nullable=False, sa_type=BigIntegerId
    )
    name: str = Field(max_length=30, nullable=False)
    content: bytes = Field(sa_type=LargeBinary, nullable=False)
    content_type: str = Field(sa_type=String(20), nullable=False)
    byte_size: int = Field(nullable=False)


class SharedEmoji(TimestampedModel, table=True):
    """Emoji do người dùng thêm, ai cũng dùng được (ADR-0040).

    `name` viết thường, không có dấu hai chấm. `added_by` trống khi người thêm đã bị xóa tài khoản.
    """

    __tablename__ = "shared_emoji"
    __table_args__ = (
        UniqueConstraint("name", name="shared_emoji_name_key"),
        Index("shared_emoji_added_by_idx", "added_by"),
    )

    id: int = id_field()
    added_by: int | None = Field(
        foreign_key="user.id", ondelete="SET NULL", nullable=True, sa_type=BigIntegerId
    )
    name: str = Field(max_length=30, nullable=False)
    content: bytes = Field(sa_type=LargeBinary, nullable=False)
    content_type: str = Field(sa_type=String(20), nullable=False)
    byte_size: int = Field(nullable=False)


class MessageReaction(TimestampedModel, table=True):
    """Một người thả một emoji vào một tin.

    Lưu tên thay vì id, vì emoji có sẵn không nằm trong database; tên là duy nhất trong kho.
    """

    __tablename__ = "message_reaction"
    __table_args__ = (
        UniqueConstraint(
            "message_id",
            "user_id",
            "emoji_name",
            name="message_reaction_message_id_user_id_emoji_name_key",
        ),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    message_id: int = Field(
        foreign_key="group_message.id", ondelete="CASCADE", nullable=False, sa_type=BigIntegerId
    )
    emoji_name: str = Field(max_length=30, nullable=False)


class GroupExpense(TimestampedModel, table=True):
    """Một khoản chi chung; `user_id` là người trả tiền (ADR-0018, ADR-0047).

    `is_settlement` là lần trả nợ: người nợ trả, người nhận là người duy nhất trong phần chia.
    """

    __tablename__ = "group_expense"
    __table_args__ = (
        CheckConstraint("amount_minor > 0", name="group_expense_amount_minor_positive"),
        Index("group_expense_group_id_idx", "group_id"),
        Index("group_expense_user_id_idx", "user_id"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    group_id: int = Field(
        foreign_key="user_group.id", ondelete="CASCADE", nullable=False, sa_type=BigIntegerId
    )
    # Tài khoản người ghi hộ bị xóa thì khoản chi của người trả vẫn còn
    recorded_by: int | None = Field(
        foreign_key="user.id", ondelete="SET NULL", nullable=True, sa_type=BigIntegerId
    )
    amount_minor: int = Field(nullable=False, sa_type=BigInteger)
    currency: str = Field(nullable=False, sa_type=String(3))
    description: str = Field(max_length=200, nullable=False)
    spent_on: date = Field(nullable=False)
    is_settlement: bool = Field(default=False, nullable=False)
    # Một `SplitMethod` của bills.py, để mở lại form sửa đúng cách chia đã dùng. Khoản ghi trước
    # #261 có thể là "exact"
    split_method: str = Field(
        default="even", max_length=10, nullable=False, sa_column_kwargs={"server_default": "even"}
    )
    # Khoản ghi trước ADR-0047: số nợ của chúng được bù trừ chung cả nhóm, không theo từng cặp
    is_netted_in_group: bool = Field(
        default=False, nullable=False, sa_column_kwargs={"server_default": true()}
    )
    # Chỉ dùng cho lần trả nợ; trống là còn chờ người nhận xác nhận số tiền (ADR-0053)
    received_confirmed_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class GroupExpenseShare(TimestampedModel, table=True):
    """Phần của một người tham gia. Số nợ luôn cộng từ bảng này, không lưu sẵn ở đâu.

    `settled_at` chỉ để hiện ai đã trả hóa đơn nào, không dùng để tính số nợ.
    """

    __tablename__ = "group_expense_share"
    __table_args__ = (
        CheckConstraint("amount_minor >= 0", name="group_expense_share_amount_minor_not_negative"),
        UniqueConstraint(
            "expense_id", "user_id", name="group_expense_share_expense_id_user_id_key"
        ),
        Index("group_expense_share_user_id_idx", "user_id"),
        Index("group_expense_share_settlement_id_idx", "settlement_id"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    expense_id: int = Field(
        foreign_key="group_expense.id", ondelete="CASCADE", nullable=False, sa_type=BigIntegerId
    )
    amount_minor: int = Field(nullable=False, sa_type=BigInteger)
    # Tiền món trước khi giảm giá, chỉ có khi chia theo món
    item_minor: int | None = Field(default=None, sa_type=BigInteger)
    settled_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    # Lần trả đã bao gồm phần này, không có khóa ngoại vì chỉ dùng khi hoàn tác lần trả đó. Trống mà
    # vẫn có `settled_at`: hai bên nợ nhau vừa bằng nhau
    settlement_id: int | None = Field(default=None, sa_type=BigIntegerId)
