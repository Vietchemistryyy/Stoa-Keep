"""Gộp emoji của các nhóm thành kho chung shared_emoji (#205, ADR-0040).

Trùng tên thì hình thêm trước giữ tên, hình sau thành `tên-2`. Tin và cảm xúc cũ của nhóm có hình bị
đổi tên được sửa theo, để vẫn hiện đúng hình đã chọn. Tin được mã hóa nên phải giải mã rồi ghi lại.

Bảng `group_emoji` được giữ, với tên đã sửa, để bản app cũ vẫn chạy đúng khi rollback (ADR-0002).

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-25 14:30:00

"""

from collections.abc import Sequence
from hashlib import sha256

import sqlalchemy as sa
from alembic import op

from stoa_keep.core.encryption import EncryptedText

revision: str = "0038"
down_revision: str | Sequence[str] | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")

# Các emoji có sẵn lúc viết migration này; kho chung không được trùng tên với chúng
BUILTIN_NAMES = (
    "thích",
    "yêu",
    "haha",
    "wow",
    "buồn",
    "giận",
    "hoan-hô",
    "cảm-ơn",
    "cười",
    "nháy-mắt",
    "lè-lưỡi",
    "hôn",
    "khóc",
    "chán",
)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
        for name in ("created_at", "updated_at")
    ]


group_emoji = sa.table(
    "group_emoji",
    sa.column("id"),
    sa.column("user_id"),
    sa.column("group_id"),
    sa.column("name"),
    sa.column("content", sa.LargeBinary()),
    sa.column("content_type"),
    sa.column("byte_size"),
    sa.column("created_at", sa.DateTime(timezone=True)),
)
shared_emoji = sa.table(
    "shared_emoji",
    sa.column("id"),
    sa.column("added_by"),
    sa.column("name"),
    sa.column("content", sa.LargeBinary()),
    sa.column("content_type"),
    sa.column("byte_size"),
    sa.column("created_at", sa.DateTime(timezone=True)),
)
group_message = sa.table(
    "group_message",
    sa.column("id"),
    sa.column("group_id"),
    sa.column("body", EncryptedText()),
    sa.column("activity"),
)
message_reaction = sa.table("message_reaction", sa.column("message_id"), sa.column("emoji_name"))


def _free_name(name: str, taken: set[str]) -> str:
    """`mèo` thành `mèo-2`, `mèo-3`..., cắt bớt để không quá 30 ký tự."""
    number = 2
    while (candidate := f"{name[: 29 - len(str(number))]}-{number}") in taken:
        number += 1
    return candidate


def _rename_in_group(connection: sa.Connection, group_id: int, new_names: dict[str, str]) -> None:
    """Sửa emoji, tin, dòng báo và cảm xúc trong một nhóm theo tên mới."""
    rows = connection.execute(
        sa.select(group_message.c.id, group_message.c.body, group_message.c.activity).where(
            group_message.c.group_id == group_id
        )
    ).all()
    for message_id, body, activity in rows:
        new_body = body
        if activity is None:
            for old_name, new_name in new_names.items():
                new_body = new_body.replace(f":{old_name}:", f":{new_name}:")
        elif activity == "emoji_added":
            new_body = new_names.get(body, body)
        if new_body != body:
            connection.execute(
                sa.update(group_message)
                .where(group_message.c.id == message_id)
                .values(body=new_body)
            )
    for old_name, new_name in new_names.items():
        connection.execute(
            sa.update(group_emoji)
            .where(group_emoji.c.group_id == group_id, group_emoji.c.name == old_name)
            .values(name=new_name)
        )
        connection.execute(
            sa.update(message_reaction)
            .where(
                message_reaction.c.emoji_name == old_name,
                message_reaction.c.message_id.in_(
                    sa.select(group_message.c.id).where(group_message.c.group_id == group_id)
                ),
            )
            .values(emoji_name=new_name)
        )


def upgrade() -> None:
    op.create_table(
        "shared_emoji",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column("added_by", BigIntegerId, sa.ForeignKey("user.id", ondelete="SET NULL")),
        sa.Column("name", sa.String(length=30), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("content_type", sa.String(length=20), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("name", name="shared_emoji_name_key"),
    )
    op.create_index("shared_emoji_added_by_idx", "shared_emoji", ["added_by"])

    connection = op.get_bind()
    emoji_rows = connection.execute(
        sa.select(group_emoji.c.id, group_emoji.c.group_id, group_emoji.c.name).order_by(
            group_emoji.c.id
        )
    ).all()
    # Tên mới không được trùng cả với tên ở nhóm khác, kể cả tên chưa chuyển tới
    taken = {*BUILTIN_NAMES, *(name for _, _, name in emoji_rows)}
    pictures: dict[str, bytes] = {}  # dấu vân tay của hình, để không giữ mọi hình trong bộ nhớ
    renamed: dict[int, dict[str, str]] = {}
    for emoji_id, group_id, name in emoji_rows:
        row = connection.execute(sa.select(group_emoji).where(group_emoji.c.id == emoji_id)).one()
        picture = sha256(row.content).digest()
        if pictures.get(name) == picture:
            continue  # hai nhóm cùng thêm một hình với cùng tên
        shared_name = name
        if name in pictures or name in BUILTIN_NAMES:
            shared_name = _free_name(name, taken)
            taken.add(shared_name)
            renamed.setdefault(group_id, {})[name] = shared_name
        pictures[shared_name] = picture
        connection.execute(
            sa.insert(shared_emoji).values(
                added_by=row.user_id,
                name=shared_name,
                content=row.content,
                content_type=row.content_type,
                byte_size=row.byte_size,
                created_at=row.created_at,
            )
        )
    for group_id, new_names in renamed.items():
        _rename_in_group(connection, group_id, new_names)


def downgrade() -> None:
    """Emoji cũ vẫn ở `group_emoji` với tên đã khớp tin; chỉ mất emoji thêm sau khi có kho chung."""
    op.drop_table("shared_emoji")
