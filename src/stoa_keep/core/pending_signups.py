"""Đăng ký đang chờ nhập mã gửi qua email (CORE-15, ADR-0019).

Tài khoản chỉ được tạo khi nhập đúng mã, nên bảng `user` không có tài khoản dùng email giả, và người
gõ email của người khác không giữ chỗ được email đó. Trình duyệt giữ một token trong cookie; phải có
cả token lẫn mã mới tạo được tài khoản.
"""

import hmac
import secrets
from datetime import datetime, timedelta

from sqlalchemy import DateTime, Index, LargeBinary, delete, func
from sqlmodel import Field, Session, SQLModel, col, select

from stoa_keep.core.clock import as_utc, utc_now
from stoa_keep.core.config import get_settings
from stoa_keep.core.db import id_field
from stoa_keep.core.passwords import hash_password
from stoa_keep.core.sessions import hash_token
from stoa_keep.core.users import (
    EMAIL_MAX_LENGTH,
    EmailAlreadyRegisteredError,
    User,
    UserError,
    create_user_with_password_hash,
    get_user_by_email,
    normalize_email,
    validate_email,
    validate_password,
)

# Lần đăng ký chờ quá lâu thì bị xóa. Số mã đã gửi tới một email cũng đếm trong khoảng này
PENDING_SIGNUP_LIFETIME = timedelta(hours=1)
MAX_WRONG_CODES = 5


class PendingSignup(SQLModel, table=True):
    __tablename__ = "pending_signup"
    __table_args__ = (
        Index("pending_signup_token_hash_key", "token_hash", unique=True),
        Index("pending_signup_email_idx", "email"),
    )

    id: int = id_field()
    token_hash: bytes = Field(sa_type=LargeBinary(32), nullable=False)
    email: str = Field(max_length=EMAIL_MAX_LENGTH, nullable=False)
    password_hash: str = Field(nullable=False)
    # HMAC chứ không phải hash thường: mã chỉ có một triệu khả năng, đọc được hash là dò ra ngay
    code_hash: bytes = Field(sa_type=LargeBinary(32), nullable=False)
    code_sent_at: datetime = Field(sa_type=DateTime(timezone=True), nullable=False)
    sent_code_count: int = Field(nullable=False, default=1)
    wrong_code_count: int = Field(nullable=False, default=0)
    created_at: datetime = Field(sa_type=DateTime(timezone=True), nullable=False)


class PendingSignupError(UserError):
    """Lỗi khi gửi hoặc nhập mã; thông báo viết cho người dùng đọc."""


class WrongCodeError(PendingSignupError):
    pass


class CodeExpiredError(PendingSignupError):
    pass


class TooManyCodesError(PendingSignupError):
    pass


def _hash_code(email: str, code: str) -> bytes:
    secret_key = get_settings().secret_key.get_secret_value()
    return hmac.digest(secret_key.encode(), f"signup-code:{email}:{code}".encode(), "sha256")


def _generate_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _require_codes_left(session: Session, email: str, now: datetime) -> None:
    """Mỗi email nhận tối đa 5 mã mỗi giờ, để không ai dùng app làm đầy hộp thư người khác."""
    sent_code_count = session.exec(
        select(func.coalesce(func.sum(PendingSignup.sent_code_count), 0)).where(
            PendingSignup.email == email,
            col(PendingSignup.created_at) > now - PENDING_SIGNUP_LIFETIME,
        )
    ).one()
    if sent_code_count >= 5:
        raise TooManyCodesError("Email này đã nhận quá nhiều mã. Hãy thử lại sau một giờ")


def start_pending_signup(
    session: Session, email: str, password: str, now: datetime | None = None
) -> tuple[str, str]:
    """Giữ lại thông tin đăng ký, trả về token cho cookie và mã để gửi qua email."""
    now = now or utc_now()
    email = normalize_email(email)
    validate_email(email)
    validate_password(password)
    if get_user_by_email(session, email) is not None:
        raise EmailAlreadyRegisteredError("Email này đã được đăng ký")
    session.exec(
        delete(PendingSignup)
        .where(col(PendingSignup.created_at) <= now - PENDING_SIGNUP_LIFETIME)
        # Để database tự so giờ: SQLite trả giờ không kèm múi giờ nên Python không so được
        .execution_options(synchronize_session=False)
    )
    _require_codes_left(session, email, now)
    token = secrets.token_urlsafe(32)
    code = _generate_code()
    session.add(
        PendingSignup(
            token_hash=hash_token(token),
            email=email,
            password_hash=hash_password(password),
            code_hash=_hash_code(email, code),
            code_sent_at=now,
            created_at=now,
        )
    )
    session.commit()
    return token, code


def cancel_pending_signup(session: Session, token: str) -> None:
    """Bỏ lần đăng ký vừa tạo khi thư không gửi được, để lần thử sau không bị tính thêm một mã."""
    session.exec(delete(PendingSignup).where(col(PendingSignup.token_hash) == hash_token(token)))
    session.commit()


def find_pending_signup(
    session: Session, token: str | None, now: datetime | None = None
) -> PendingSignup | None:
    if not token:
        return None
    return session.exec(
        select(PendingSignup).where(
            PendingSignup.token_hash == hash_token(token),
            col(PendingSignup.created_at) > (now or utc_now()) - PENDING_SIGNUP_LIFETIME,
        )
    ).first()


def renew_signup_code(session: Session, pending: PendingSignup, now: datetime | None = None) -> str:
    """Đổi sang mã mới và trả về mã đó. Mã cũ hết tác dụng, số lần nhập sai đếm lại từ đầu."""
    now = now or utc_now()
    # Khóa dòng: bấm gửi lại hai lần liền thì lần sau thấy lần trước vừa gửi
    session.refresh(pending, with_for_update=True)
    if now - as_utc(pending.code_sent_at) < timedelta(minutes=1):
        raise TooManyCodesError("Mã vừa được gửi. Hãy đợi một phút rồi bấm lại")
    _require_codes_left(session, pending.email, now)
    code = _generate_code()
    pending.code_hash = _hash_code(pending.email, code)
    pending.code_sent_at = now
    pending.sent_code_count += 1
    pending.wrong_code_count = 0
    session.add(pending)
    session.commit()
    session.refresh(pending)
    return code


def confirm_signup(
    session: Session, pending: PendingSignup, code: str, now: datetime | None = None
) -> User:
    """Đúng mã thì tạo tài khoản và xóa mọi lần đăng ký đang chờ của email đó."""
    now = now or utc_now()
    digits = "".join(code.split())
    if not digits:
        raise WrongCodeError("Bạn chưa nhập mã")
    # Khóa dòng: nhiều lần đoán gửi cùng lúc vẫn được đếm đủ
    session.refresh(pending, with_for_update=True)
    if now - as_utc(pending.code_sent_at) >= timedelta(minutes=15):
        raise CodeExpiredError("Mã đã hết hạn. Hãy bấm Gửi lại mã để nhận mã mới")
    if pending.wrong_code_count >= MAX_WRONG_CODES:
        raise CodeExpiredError("Bạn đã nhập sai quá nhiều lần. Hãy bấm Gửi lại mã để nhận mã mới")
    if not hmac.compare_digest(pending.code_hash, _hash_code(pending.email, digits)):
        pending.wrong_code_count += 1
        session.add(pending)
        session.commit()
        session.refresh(pending)
        raise WrongCodeError("Mã chưa đúng. Hãy xem lại thư mới nhất")
    email, password_hash = pending.email, pending.password_hash
    session.exec(delete(PendingSignup).where(col(PendingSignup.email) == email))
    # Commit chung với lệnh xóa ở trên; email vừa có người đăng ký thì cả hai cùng được hoàn lại
    return create_user_with_password_hash(session, email, password_hash, email_verified_at=now)
