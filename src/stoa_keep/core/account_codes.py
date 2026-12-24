"""Mã gửi qua email cho tài khoản đã có: đặt lại mật khẩu và xác minh email (CORE-18, ADR-0032).

Mã được tính từ khóa bí mật của app nên không cần lưu. Mật khẩu hiện tại nằm trong phép tính, vì vậy
đổi mật khẩu xong thì mã đặt lại đã gửi hết tác dụng.
"""

import hmac
from datetime import datetime, timedelta
from typing import Literal

from sqlmodel import Session, select

from stoa_keep.core.clock import utc_now
from stoa_keep.core.config import get_settings
from stoa_keep.core.passwords import hash_password
from stoa_keep.core.sessions import delete_all_sessions
from stoa_keep.core.users import (
    User,
    UserError,
    get_user_by_email,
    normalize_email,
    validate_password,
)

CodePurpose = Literal["reset-password", "verify-email"]


class WrongAccountCodeError(UserError):
    pass


def create_account_code(user: User, purpose: CodePurpose, now: datetime | None = None) -> str:
    """Mã 8 ký tự dạng `abcd-efgh`, dùng được ít nhất 15 phút và không quá 30 phút.

    Mọi lần gửi trong cùng một quãng 15 phút ra cùng một mã, nên thư nào tới trước cũng dùng được.
    Bảng chữ bỏ các ký tự dễ đọc nhầm: 0 và o, 1 và l, i.
    """
    period = int((now or utc_now()).timestamp()) // (15 * 60)
    number = int.from_bytes(
        hmac.digest(
            get_settings().secret_key.get_secret_value().encode(),
            f"{purpose}:{user.id}:{user.email}:{user.password_hash}:{period}".encode(),
            "sha256",
        )
    )
    characters = ""
    for _ in range(8):
        number, position = divmod(number, 31)
        characters += "abcdefghjkmnpqrstuvwxyz23456789"[position]
    return f"{characters[:4]}-{characters[4:]}"


def _require_right_code(user: User, purpose: CodePurpose, code: str, now: datetime | None) -> None:
    """Nhận mã của quãng hiện tại và quãng ngay trước. Gõ hoa, thiếu gạch nối vẫn đúng."""
    now = now or utc_now()
    typed_code = "".join(code.lower().replace("-", "").split()).encode()
    right_codes = [
        create_account_code(user, purpose, moment).replace("-", "").encode()
        for moment in (now, now - timedelta(minutes=15))
    ]
    if not any(hmac.compare_digest(typed_code, right_code) for right_code in right_codes):
        raise WrongAccountCodeError("Mã chưa đúng hoặc đã hết hạn")


def find_recoverable_user(session: Session, email: str) -> User | None:
    """Tài khoản tự đặt lại được mật khẩu qua email này.

    Email chưa xác minh thì không: nó có thể là của người khác, và người đó sẽ vào đọc được chi tiêu
    và nhật ký của chủ tài khoản.
    """
    user = get_user_by_email(session, email)
    if user is None or user.email_verified_at is None or user.locked_at is not None:
        return None
    return user


def reset_password_with_code(
    session: Session, email: str, code: str, new_password: str, now: datetime | None = None
) -> User:
    """Đặt mật khẩu mới và đăng xuất mọi thiết bị.

    Email không có tài khoản cũng báo như sai mã, để không lộ ai có tài khoản.
    """
    validate_password(new_password)
    # Khóa dòng: hai lần gửi cùng một mã thì lần sau thấy mật khẩu đã đổi và mã hết tác dụng
    session.exec(
        select(User)
        .where(User.email == normalize_email(email))
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    user = find_recoverable_user(session, email)
    if user is None:
        raise WrongAccountCodeError("Mã chưa đúng hoặc đã hết hạn")
    _require_right_code(user, "reset-password", code, now)
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    session.add(user)
    delete_all_sessions(session, user.id)  # commit luôn mật khẩu mới trong cùng transaction
    return user


def verify_email_with_code(
    session: Session, user: User, code: str, now: datetime | None = None
) -> None:
    _require_right_code(user, "verify-email", code, now)
    user.email_verified_at = now or utc_now()
    session.add(user)
    session.commit()
