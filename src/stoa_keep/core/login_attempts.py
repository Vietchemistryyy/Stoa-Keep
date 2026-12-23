"""Giới hạn số lần thử mật khẩu ở trang đăng nhập (CORE-12, ADR-0013).

Mỗi lần thử được đếm theo IP và theo email. Phần theo email tách làm hai bộ đếm: một cho thiết bị
lạ, một cho thiết bị từng đăng nhập đúng tài khoản đó. Nhờ vậy người lạ gõ sai liên tục chỉ chặn
được thiết bị lạ, không chặn được chủ tài khoản trên máy quen.

Bộ đếm nằm trong database nên không mất khi app ngủ hoặc khởi động lại.
"""

import hmac
from datetime import datetime, timedelta

from sqlalchemy import DateTime, Index, LargeBinary, case, delete
from sqlalchemy.dialects import postgresql, sqlite
from sqlmodel import Field, Session, SQLModel, col, select

from stoa_keep.core.clock import utc_now
from stoa_keep.core.config import get_settings
from stoa_keep.core.users import UserError, normalize_email

# Các thông báo bên dưới nói "15 phút", đổi ở đây thì đổi cả câu chữ
ATTEMPT_WINDOW = timedelta(minutes=15)


class LoginAttemptCounter(SQLModel, table=True):
    """Số lần thử của một IP hoặc một email. Chỉ lưu HMAC, không lưu IP hay email người ta gõ."""

    __tablename__ = "login_attempt_counter"
    __table_args__ = (Index("login_attempt_counter_window_started_at_idx", "window_started_at"),)

    key_hash: bytes = Field(sa_type=LargeBinary(32), primary_key=True)
    attempt_count: int = Field(nullable=False)
    window_started_at: datetime = Field(sa_type=DateTime(timezone=True), nullable=False)


class TooManyLoginAttemptsError(UserError):
    pass


def _sign(purpose: str, value: str) -> bytes:
    secret_key = get_settings().secret_key.get_secret_value()
    return hmac.digest(secret_key.encode(), f"{purpose}:{value}".encode(), "sha256")


def create_device_token(email: str) -> str:
    """Giá trị cookie chứng nhận thiết bị này từng đăng nhập đúng tài khoản của `email`."""
    return _sign("known-device", normalize_email(email)).hex()


def _ip_key(client_ip: str) -> bytes:
    return _sign("attempts-from-ip", client_ip)


def _is_known_device(email: str, device_token: str | None) -> bool:
    return hmac.compare_digest((device_token or "").encode(), create_device_token(email).encode())


def _account_key(email: str, is_known_device: bool) -> bytes:
    purpose = "attempts-from-known-device" if is_known_device else "attempts-from-new-device"
    return _sign(purpose, normalize_email(email))


def _count_attempt(session: Session, key_hash: bytes, now: datetime) -> int:
    """Cộng một lượt và trả về tổng số lượt trong cửa sổ hiện tại.

    Đọc và cộng trong cùng một câu lệnh, nên nhiều yêu cầu đến cùng lúc vẫn được đếm đủ. Cửa sổ tính
    từ lượt đầu tiên và không dài thêm khi thử tiếp.
    """
    dialect = postgresql if session.get_bind().dialect.name == "postgresql" else sqlite
    is_expired = col(LoginAttemptCounter.window_started_at) <= now - ATTEMPT_WINDOW
    count: int = session.exec(
        dialect.insert(LoginAttemptCounter)
        .values(key_hash=key_hash, attempt_count=1, window_started_at=now)
        .on_conflict_do_update(
            index_elements=["key_hash"],
            set_={
                "attempt_count": case(
                    (is_expired, 1), else_=col(LoginAttemptCounter.attempt_count) + 1
                ),
                "window_started_at": case(
                    (is_expired, now), else_=col(LoginAttemptCounter.window_started_at)
                ),
            },
        )
        .returning(col(LoginAttemptCounter.attempt_count))
    ).scalar_one()
    # Dọn bộ đếm cũ. Dòng đang được request khác ghi thì bỏ qua, để hai request không chờ lẫn nhau
    session.exec(
        delete(LoginAttemptCounter).where(
            col(LoginAttemptCounter.key_hash).in_(
                select(LoginAttemptCounter.key_hash)
                .where(is_expired)
                .with_for_update(skip_locked=True)
            )
        )
    )
    session.commit()
    return count


def register_login_attempt(
    session: Session,
    client_ip: str,
    email: str,
    device_token: str | None,
    now: datetime | None = None,
) -> None:
    """Đếm một lần thử, gọi trước khi kiểm tra mật khẩu. Hết lượt thì báo lỗi.

    Không tra xem email có tài khoản hay không: email nào cũng được đếm và báo lỗi như nhau, nên
    thông báo không để lộ ai có tài khoản.
    """
    now = now or utc_now()
    # IP hết lượt thì dừng ở đây, không tính vào email: một IP không tự mình chặn được một tài khoản
    if _count_attempt(session, _ip_key(client_ip), now) > 5:
        raise TooManyLoginAttemptsError("Đăng nhập sai quá nhiều lần. Hãy thử lại sau 15 phút")
    is_known_device = _is_known_device(email, device_token)
    count = _count_attempt(session, _account_key(email, is_known_device), now)
    if is_known_device and count > 5:
        raise TooManyLoginAttemptsError("Đăng nhập sai quá nhiều lần. Hãy thử lại sau 15 phút")
    if not is_known_device and count > 10:
        raise TooManyLoginAttemptsError(
            "Email này vừa bị nhập sai mật khẩu quá nhiều lần. Hãy thử lại sau 15 phút, hoặc dùng"
            " thiết bị bạn từng đăng nhập"
        )


def forget_login_attempts(
    session: Session, client_ip: str, email: str, device_token: str | None
) -> None:
    """Gõ đúng mật khẩu thì xóa bộ đếm vừa dùng.

    Chủ tài khoản đăng nhập trên máy quen không xóa bộ đếm của thiết bị lạ, nếu không kẻ đang dò sẽ
    được thêm lượt.
    """
    account_key = _account_key(email, _is_known_device(email, device_token))
    session.exec(
        delete(LoginAttemptCounter).where(
            col(LoginAttemptCounter.key_hash).in_([_ip_key(client_ip), account_key])
        )
    )
    session.commit()
