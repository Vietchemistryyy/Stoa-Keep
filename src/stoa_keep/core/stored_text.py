"""Mã hóa chữ và số đã lưu từ trước khi cột của nó được mã hóa (ADR-0050).

`stoa-keep migrate` gọi hàm này mỗi lần container khởi động.
"""

from typing import Any

from sqlalchemy import Column, Text, type_coerce
from sqlmodel import Session, SQLModel, select, update

from stoa_keep.core.config import get_settings
from stoa_keep.core.encryption import ENCRYPTED_MARK, EncryptedInteger, EncryptedText


def encrypt_stored_text(session: Session) -> int:
    """Mã hóa mọi cột `EncryptedText`, `EncryptedInteger` còn để thường, trả số ô vừa mã hóa.

    Tự tìm cột trong metadata, nên thêm cột mới thì không phải sửa ở đây. Người gọi phải nạp đủ
    model trước. Lưu từng phần, nên dừng giữa chừng thì lần sau làm tiếp.
    """
    if get_settings().message_encryption_key is None:
        return 0
    return sum(
        _encrypt_column(session, column)
        for table in SQLModel.metadata.sorted_tables
        for column in table.columns
        if isinstance(column.type, EncryptedText | EncryptedInteger)
    )


def _encrypt_column(session: Session, column: Column[Any]) -> int:
    table = column.table
    [primary_key] = table.primary_key
    # type_coerce để thấy đúng chữ đang nằm trong database, không qua bước giải mã
    stored = type_coerce(column, Text)
    unencrypted = (
        select(primary_key, stored)
        .where(stored != "", stored.not_like(f"{ENCRYPTED_MARK}%"))
        .limit(500)
    )
    count = 0
    while rows := session.exec(unencrypted).all():
        for row_id, content in rows:
            value = int(content) if isinstance(column.type, EncryptedInteger) else content
            # Chỉ ghi đè khi chữ vẫn như lúc đọc, vì bản app cũ có thể còn đang nhận người dùng
            session.exec(
                update(table)
                .where(primary_key == row_id, stored == content)
                .values({column: value, table.c.updated_at: table.c.updated_at})
            )
        session.commit()
        count += len(rows)
    return count
