"""Băm và kiểm tra mật khẩu bằng Argon2 (ADR-0001). Không bao giờ lưu hay log mật khẩu gốc.

Argon2 cố ý chậm và tốn bộ nhớ: đăng nhập một lần mất vài chục mili giây thì không sao, nhưng kẻ
lấy được database muốn thử hàng tỷ mật khẩu sẽ tốn rất nhiều thời gian và tiền phần cứng.
Mỗi lần băm có một "muối" (salt) ngẫu nhiên riêng, nên hai người cùng mật khẩu vẫn ra hai hash khác.
"""

from threading import Lock

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()

# Băm lần lượt để tiết kiệm bộ nhớ, vì Argon2 cố ý tốn bộ nhớ. Tổng thời gian không lâu hơn, vì máy
# chủ có chưa tới một CPU.
_hashing_lock = Lock()

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128  # chặn mật khẩu khổng lồ làm tốn CPU khi băm


def hash_password(password: str) -> str:
    with _hashing_lock:
        return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """True nếu mật khẩu khớp. Không báo lỗi khi sai, để nơi gọi không phải bắt exception."""
    try:
        with _hashing_lock:
            return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """True khi hash được tạo với thông số cũ (yếu hơn hiện tại) và nên băm lại lúc đăng nhập."""
    return _hasher.check_needs_rehash(password_hash)


# Hash của một mật khẩu không ai biết. Khi email không tồn tại, vẫn kiểm tra mật khẩu với hash
# này để thời gian phản hồi giống hệt lúc sai mật khẩu: kẻ tấn công không đo được email nào có thật.
DUMMY_PASSWORD_HASH = hash_password("stoa-keep-dummy-password-for-timing")
