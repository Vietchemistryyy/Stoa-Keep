"""Phiên đăng nhập lưu trong database (system design mục 5.6, issue #17).

Cách hoạt động:
1. Đăng nhập đúng: tạo một token ngẫu nhiên 32 byte, gửi về trình duyệt trong cookie.
2. Database chỉ lưu SHA-256 của token. Kẻ đọc trộm được database cũng không dùng được token,
   vì không đảo ngược được hash về token gốc.
3. Mỗi request: băm token trong cookie, tìm dòng có hash đó và còn hạn, ra được user.
4. Mỗi lần dùng app, hạn của phiên được dời tiếp. Bỏ không dùng quá `session_days` ngày thì phiên
   hết hạn.
5. Đăng xuất: xóa dòng đó. Cookie cũ thành vô dụng ngay, kể cả khi ai đó đã sao chép nó.

Khác với cookie ký sẵn (stateless): ở đây server luôn có quyền thu hồi một phiên bất kỳ.
"""

import hashlib
import secrets
from datetime import datetime, timedelta

from sqlalchemy import DateTime, Index, LargeBinary, UniqueConstraint, delete
from sqlmodel import Field, Session, SQLModel, col, select

from stoa_keep.core.clock import as_utc, utc_now
from stoa_keep.core.config import get_settings
from stoa_keep.core.db import id_field, user_id_field
from stoa_keep.core.passwords import hash_password, verify_password
from stoa_keep.core.users import InvalidPasswordError, User, UserError, validate_password

# Chỉ gia hạn phiên và cập nhật last_seen_at của nó khi lần cuối đã cũ hơn khoảng này, để không ghi
# database mỗi request.
LAST_SEEN_UPDATE_INTERVAL = timedelta(minutes=5)


class UserSession(SQLModel, table=True):
    __tablename__ = "user_session"
    __table_args__ = (
        Index("user_session_user_id_idx", "user_id"),
        UniqueConstraint("token_hash", name="user_session_token_hash_key"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    token_hash: bytes = Field(sa_type=LargeBinary(32), nullable=False)
    created_at: datetime = Field(default_factory=utc_now, sa_type=DateTime(timezone=True))
    expires_at: datetime = Field(sa_type=DateTime(timezone=True), nullable=False)
    last_seen_at: datetime = Field(default_factory=utc_now, sa_type=DateTime(timezone=True))


class WrongPasswordError(UserError):
    pass


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def create_session(session: Session, user: User, now: datetime | None = None) -> str:
    """Tạo phiên mới cho user, trả về token gốc (chỉ token này được gửi vào cookie)."""
    now = now or utc_now()
    token = secrets.token_urlsafe(32)
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            created_at=now,
            last_seen_at=now,
            expires_at=now + timedelta(days=get_settings().session_days),
        )
    )
    user.last_active_at = now
    session.add(user)
    session.commit()
    return token


def get_user_for_token(session: Session, token: str, now: datetime | None = None) -> User | None:
    """Tìm user của một token. Phiên hết hiệu lực hoặc tài khoản bị khóa thì trả None."""
    now = now or utc_now()
    result = session.exec(
        select(UserSession, User)
        .join(User, col(User.id) == col(UserSession.user_id))
        .where(UserSession.token_hash == hash_token(token))
    ).first()
    if result is None:
        return None
    user_session, user = result
    if user.locked_at is not None:
        # Khóa đã xóa mọi phiên, nhưng một lần đăng nhập đúng lúc đó vẫn có thể vừa tạo phiên mới
        return None
    if as_utc(user_session.expires_at) <= now:
        session.delete(user_session)
        session.commit()
        return None
    if now - as_utc(user_session.last_seen_at) > LAST_SEEN_UPDATE_INTERVAL:
        user_session.last_seen_at = now
        user_session.expires_at = now + timedelta(days=get_settings().session_days)
        session.add(user_session)
        session.commit()
        session.refresh(user)
    return user


def record_activity(session: Session, user: User, now: datetime | None = None) -> None:
    """Ghi là user vừa dùng app, để người khác thấy ai đang hoạt động (ADR-0036).

    Không đổi mã thay đổi (ADR-0035): không ai có thông báo mới, mà đổi thì mọi trang đang mở
    đều hỏi lại chuông mỗi phút. Mở nhiều thẻ thì chỉ ghi một lần.
    """
    now = now or utc_now()
    if user.last_active_at and now - as_utc(user.last_active_at) < timedelta(seconds=50):
        return
    user.last_active_at = now
    session.add(user)
    session.info["keeps_change_marker"] = True
    session.commit()


def delete_session(session: Session, token: str) -> None:
    """Đăng xuất: xóa phiên của token này. Token không tồn tại thì không làm gì."""
    session.exec(delete(UserSession).where(col(UserSession.token_hash) == hash_token(token)))
    session.commit()


def delete_all_sessions(session: Session, user_id: int) -> None:
    """Đăng xuất khỏi mọi thiết bị."""
    session.exec(delete(UserSession).where(col(UserSession.user_id) == user_id))
    session.commit()


def change_password(session: Session, user: User, current_password: str, new_password: str) -> None:
    """User tự đổi mật khẩu. Mọi phiên cũ bị đăng xuất, kể cả phiên mà người lạ đang giữ."""
    if not verify_password(user.password_hash, current_password):
        raise WrongPasswordError("Mật khẩu hiện tại không đúng")
    validate_password(new_password)
    if new_password == current_password:
        raise InvalidPasswordError("Mật khẩu mới phải khác mật khẩu hiện tại")
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    session.add(user)
    delete_all_sessions(session, user.id)  # commit luôn mật khẩu mới trong cùng transaction
