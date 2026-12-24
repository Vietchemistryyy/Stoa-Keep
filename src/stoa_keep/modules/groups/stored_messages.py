"""Mã hóa các tin và ảnh đã lưu từ trước khi có khóa (ADR-0031).

`stoa-keep migrate` gọi hàm này mỗi lần container khởi động, nên thêm khóa rồi khởi động lại là đủ.
"""

from sqlalchemy import LargeBinary, Text, func, type_coerce
from sqlmodel import Session, col, select, update

from stoa_keep.core.config import get_settings
from stoa_keep.core.encryption import ENCRYPTED_MARK
from stoa_keep.modules.groups.models import GroupImage, GroupMessage


def encrypt_stored_messages(session: Session) -> int:
    """Trả số tin và ảnh vừa mã hóa; chưa đặt khóa thì không làm gì.

    Lưu từng phần, nên dừng giữa chừng thì lần sau làm tiếp. Bản app cũ có thể còn đang chạy: chỉ
    ghi đè khi nội dung vẫn như lúc đọc, để không làm tin vừa bị xóa sống lại.
    """
    if get_settings().message_encryption_key is None:
        return 0
    return _encrypt_bodies(session) + _encrypt_images(session)


def _encrypt_bodies(session: Session) -> int:
    # type_coerce để thấy đúng chữ đang nằm trong database, không qua bước giải mã
    stored_body = type_coerce(col(GroupMessage.body), Text)
    unencrypted = (
        select(GroupMessage.id, stored_body)
        .where(stored_body != "", stored_body.not_like(f"{ENCRYPTED_MARK}%"))
        .limit(500)
    )
    count = 0
    while rows := session.exec(unencrypted).all():
        for message_id, body in rows:
            session.exec(
                update(GroupMessage)
                .where(col(GroupMessage.id) == message_id, stored_body == body)
                .values(body=body, updated_at=col(GroupMessage.updated_at))
            )
        session.commit()
        count += len(rows)
    return count


def _encrypt_images(session: Session) -> int:
    stored_content = type_coerce(col(GroupImage.content), LargeBinary)
    is_unencrypted = (
        func.substr(stored_content, 1, len(ENCRYPTED_MARK), type_=LargeBinary)
        != ENCRYPTED_MARK.encode()
    )
    image_ids = session.exec(select(GroupImage.id).where(is_unencrypted)).all()
    # Từng ảnh một, vì máy chủ chỉ có 512 MB bộ nhớ
    for image_id in image_ids:
        content = session.exec(select(stored_content).where(GroupImage.id == image_id)).first()
        session.exec(
            update(GroupImage)
            .where(col(GroupImage.id) == image_id, is_unencrypted)
            .values(content=content, updated_at=col(GroupImage.updated_at))
        )
        session.commit()
    return len(image_ids)
