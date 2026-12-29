"""Mã hóa nội dung trước khi lưu vào database, giải mã khi đọc ra (ADR-0031).

Khai báo cột bằng `EncryptedText` hoặc `EncryptedBytes` là đủ, code đọc ghi không phải làm gì thêm.
Chưa đặt khóa thì nội dung được lưu nguyên. Giá trị đã mã hóa có `ENCRYPTED_MARK` ở đầu, nên nội
dung cũ chưa mã hóa vẫn đọc được bên cạnh nội dung mới.

Không tìm kiếm hay so sánh được các cột này bằng SQL: cùng một nội dung, mỗi lần mã hóa ra một khác.
"""

import base64
import logging
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import Dialect, LargeBinary, Text
from sqlalchemy.exc import DontWrapMixin
from sqlalchemy.types import TypeDecorator

from stoa_keep.core.config import get_settings

logger = logging.getLogger(__name__)

# Đã nằm trong database, nên không đổi; đổi cách mã hóa thì thêm một dấu mới
ENCRYPTED_MARK = "encrypted:v1:"
UNREADABLE_TEXT = "[Không giải mã được nội dung này]"


class UnreadableContentError(DontWrapMixin, Exception):
    """Đang thiếu khóa hoặc sai khóa, làm tiếp thì trả số sai hoặc ghi đè lên nội dung thật.

    `DontWrapMixin` để SQLAlchemy không bọc lỗi này thành lỗi database.
    """

    def __init__(self) -> None:
        super().__init__("Máy chủ đang không đọc được nội dung đã lưu. Hãy thử lại sau.")


@lru_cache
def _cipher_for(key: str) -> Fernet:
    return Fernet(key)


def _cipher() -> Fernet | None:
    key = get_settings().message_encryption_key
    return _cipher_for(key.get_secret_value()) if key else None


def _decrypt(token: bytes) -> bytes | None:
    """None khi thiếu khóa, sai khóa hoặc nội dung bị hỏng."""
    cipher = _cipher()
    try:
        if cipher is not None:
            return cipher.decrypt(token)
    except InvalidToken:
        pass
    logger.error("Không giải mã được nội dung, hãy kiểm tra STOA_MESSAGE_ENCRYPTION_KEY")
    return None


class EncryptedText(TypeDecorator[str]):
    """Cột chữ được mã hóa. Chuỗi rỗng giữ nguyên, để vẫn biết tin nào không có chữ.

    Không giải mã được thì đọc ra một câu thay thế, để một tin hỏng không làm cả trang báo lỗi.
    Câu đó không được ghi ngược lại: form sửa gửi lại cả những ô người dùng không đụng tới.
    """

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect: Dialect) -> str | None:
        if value == UNREADABLE_TEXT:
            raise UnreadableContentError()
        cipher = _cipher()
        if not value or cipher is None:
            return value
        return ENCRYPTED_MARK + cipher.encrypt(value.encode()).decode()

    def process_result_value(self, value: str | None, dialect: Dialect) -> str | None:
        if value is None or not value.startswith(ENCRYPTED_MARK):
            return value
        content = _decrypt(value.removeprefix(ENCRYPTED_MARK).encode())
        return UNREADABLE_TEXT if content is None else content.decode()


class EncryptedBytes(TypeDecorator[bytes]):
    """Cột nhị phân được mã hóa, ví dụ ảnh. Không giải mã được thì đọc ra rỗng."""

    impl = LargeBinary
    cache_ok = True

    def process_bind_param(self, value: bytes | None, dialect: Dialect) -> bytes | None:
        cipher = _cipher()
        if not value or cipher is None:
            return value
        # Fernet trả về base64, lưu dạng gốc để ảnh không nặng thêm một phần ba
        return ENCRYPTED_MARK.encode() + base64.urlsafe_b64decode(cipher.encrypt(value))

    def process_result_value(self, value: bytes | None, dialect: Dialect) -> bytes | None:
        if value is None or not value.startswith(ENCRYPTED_MARK.encode()):
            return value
        token = base64.urlsafe_b64encode(value.removeprefix(ENCRYPTED_MARK.encode()))
        return _decrypt(token) or b""


class EncryptedInteger(TypeDecorator[int]):
    """Cột số được mã hóa, nằm trong database dưới dạng chữ (ADR-0050).

    `minimum` và `maximum` thay cho ràng buộc CHECK, vì database không đọc được số để kiểm tra.
    Không giải mã được thì báo lỗi thay vì trả một số sai.
    """

    impl = Text
    cache_ok = True

    def __init__(self, minimum: int, maximum: int | None = None) -> None:
        super().__init__()
        self.minimum = minimum
        self.maximum = maximum

    def process_bind_param(self, value: int | None, dialect: Dialect) -> str | None:
        if value is None:
            return None
        if value < self.minimum or (self.maximum is not None and value > self.maximum):
            raise ValueError("Số nằm ngoài khoảng cho phép của cột")
        return EncryptedText().process_bind_param(str(value), dialect)

    def process_result_value(self, value: str | None, dialect: Dialect) -> int | None:
        content = EncryptedText().process_result_value(value, dialect)
        if content == UNREADABLE_TEXT:
            raise UnreadableContentError()
        return None if content is None else int(content)
