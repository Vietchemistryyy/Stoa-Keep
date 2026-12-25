"""Tài khoản người dùng: bảng `user` và các thao tác tạo, tìm, xác thực.

Nằm ở `core` vì mọi module đều cần biết "dữ liệu này của ai" (ADR-0007). Mỗi user có múi giờ,
giờ cắt ngày và loại tiền mặc định riêng; "hôm nay" của một user tính bằng `logical_today_for`.
"""

import re
from collections.abc import Callable
from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import CheckConstraint, DateTime, Index, String, UniqueConstraint, false, true
from sqlalchemy.exc import IntegrityError
from sqlmodel import Field, Session, col, select

from stoa_keep.core.clock import logical_date, utc_now
from stoa_keep.core.config import get_settings
from stoa_keep.core.db import TimestampedModel, id_field
from stoa_keep.core.money import CURRENCY_DECIMALS
from stoa_keep.core.passwords import (
    DUMMY_PASSWORD_HASH,
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    hash_password,
    password_needs_rehash,
    verify_password,
)

EMAIL_MAX_LENGTH = 254

# "system" là theo cài đặt sáng tối của máy đang dùng
ColorMode = Literal["light", "dark", "system"]


class User(TimestampedModel, table=True):
    __tablename__ = "user"
    __table_args__ = (
        CheckConstraint("day_start_hour BETWEEN 0 AND 23", name="user_day_start_hour_range"),
        CheckConstraint("email = lower(email)", name="user_email_lowercase"),
        UniqueConstraint("email", name="user_email_key"),
        Index("user_google_subject_key", "google_subject", unique=True),
    )

    id: int = id_field()
    email: str = Field(nullable=False, max_length=EMAIL_MAX_LENGTH)
    # Chuỗi rỗng là chưa có mật khẩu: tài khoản tạo bằng Google (ADR-0033)
    password_hash: str = Field(nullable=False)
    # Mã cố định của tài khoản Google đã nối; None là chưa nối
    google_subject: str | None = Field(default=None, max_length=255)
    timezone: str = Field(nullable=False, default="Asia/Ho_Chi_Minh")
    day_start_hour: int = Field(nullable=False, default=4)
    default_currency: str = Field(nullable=False, default="VND", sa_type=String(3))
    # Chỉ `grant_admin` đặt giá trị này; không form hay route nào trên web được đổi nó
    is_admin: bool = Field(
        nullable=False, default=False, sa_column_kwargs={"server_default": false()}
    )
    # Mật khẩu tạm do admin đặt: phải đổi ngay sau khi đăng nhập mới dùng tiếp được app
    must_change_password: bool = Field(
        nullable=False, default=False, sa_column_kwargs={"server_default": false()}
    )
    # Có giá trị là tài khoản đang bị khóa
    locked_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    # Lưu ở đây chứ không suy từ `user_session`, vì đăng xuất là phiên bị xóa
    last_active_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    display_name: str | None = Field(default=None, max_length=40)
    # Mã SHA-256 của ảnh đại diện, là một phần địa chỉ ảnh; None là chưa có ảnh. Nằm ở đây để đầu
    # trang nào cũng dựng được mà không phải đọc bảng `user_avatar`
    avatar_version: str | None = Field(default=None, max_length=64)
    # None là chưa ai chứng minh email này có thật: tài khoản có từ trước khi app gửi được thư
    # (ADR-0019), hoặc tạo bằng lệnh. Tài khoản đó vẫn đăng nhập bình thường
    email_verified_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    # Giao diện tự chọn, xem `core/appearance.py`
    color_mode: ColorMode = Field(
        nullable=False,
        default="light",
        sa_type=String(6),
        sa_column_kwargs={"server_default": "light"},
    )
    scene_theme_key: str | None = Field(default=None, max_length=30)
    has_large_text: bool = Field(
        nullable=False, default=False, sa_column_kwargs={"server_default": false()}
    )
    has_still_scene: bool = Field(
        nullable=False, default=False, sa_column_kwargs={"server_default": false()}
    )
    # Câu tự khắc lên cảnh nền, thay lời chào của chủ đề
    own_inscription: str | None = Field(default=None, max_length=24)

    # Máy nào nhận thông báo thì lưu ở `push_device`; có kêu hay không là chung cho mọi máy
    plays_notification_sound: bool = Field(
        nullable=False, default=True, sa_column_kwargs={"server_default": true()}
    )
    # Tắt sẵn: thông báo chỉ nói ai vừa nhắn, để người đứng cạnh không đọc được
    shows_message_preview: bool = Field(
        nullable=False, default=False, sa_column_kwargs={"server_default": false()}
    )
    # Tắt thì người khác không thấy mình đang hoạt động, và mình cũng không thấy của họ (ADR-0036)
    shows_activity_status: bool = Field(
        nullable=False, default=True, sa_column_kwargs={"server_default": true()}
    )
    # Tạm im tới lúc này; số trên chuông vẫn đếm
    push_paused_until: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    # Tạm im tới khi tự bật lại, không có giờ hết (ADR-0045)
    is_push_paused_indefinitely: bool = Field(
        nullable=False, default=False, sa_column_kwargs={"server_default": false()}
    )

    @property
    def has_password(self) -> bool:
        return bool(self.password_hash)

    @property
    def shown_name(self) -> str:
        """Tên hiện trên giao diện: tên tự đặt, chưa đặt thì là phần trước @ của email."""
        return self.display_name or self.email.partition("@")[0]


class UserError(ValueError):
    """Lỗi dữ liệu khi tạo hoặc sửa user; thông báo viết cho người dùng đọc."""


class InvalidEmailError(UserError):
    pass


class InvalidPasswordError(UserError):
    pass


class InvalidDisplayNameError(UserError):
    pass


class EmailAlreadyRegisteredError(UserError):
    pass


class UserNotFoundError(UserError):
    pass


class AccountLockedError(UserError):
    pass


# ---------- Hook khi tạo user ----------
# `core` không được import module nghiệp vụ, nhưng module cần tạo dữ liệu mặc định cho user mới
# (ví dụ danh mục chi tiêu). Cách giải: module tự đăng ký một hàm ở đây lúc app khởi động, `core`
# chỉ gọi lại các hàm đã đăng ký. Đây là đảo ngược phụ thuộc, cùng ý tưởng với ADR-0009.
UserCreatedHook = Callable[[Session, "User"], None]
_user_created_hooks: list[UserCreatedHook] = []


def register_user_created_hook(hook: UserCreatedHook) -> None:
    """Đăng ký hàm chạy sau khi tạo user, trong cùng transaction. Đăng ký trùng thì bỏ qua."""
    if hook not in _user_created_hooks:
        _user_created_hooks.append(hook)


def clear_user_created_hooks() -> None:
    """Chỉ dùng trong test."""
    _user_created_hooks.clear()


# ---------- Service ----------
_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(email: str) -> str:
    return email.strip().lower()


def validate_email(email: str) -> None:
    """Báo `InvalidEmailError` với lý do cụ thể nếu email trống, quá dài hoặc sai dạng."""
    email = normalize_email(email)
    if not email:
        raise InvalidEmailError("Bạn chưa nhập email")
    if len(email) > EMAIL_MAX_LENGTH:
        raise InvalidEmailError(f"Email quá dài, tối đa {EMAIL_MAX_LENGTH} ký tự")
    if not _EMAIL_PATTERN.match(email):
        raise InvalidEmailError("Email chưa đúng dạng. Ví dụ đúng: ten@example.com")


def validate_password(password: str) -> None:
    """Báo `InvalidPasswordError` nói rõ mật khẩu đang dài bao nhiêu và cần bao nhiêu."""
    if not password:
        raise InvalidPasswordError("Bạn chưa nhập mật khẩu")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise InvalidPasswordError(
            f"Mật khẩu quá ngắn: mới {len(password)} ký tự, cần ít nhất {MIN_PASSWORD_LENGTH} ký tự"
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise InvalidPasswordError(
            f"Mật khẩu quá dài: {len(password)} ký tự, tối đa {MAX_PASSWORD_LENGTH} ký tự"
        )


def create_user(
    session: Session,
    email: str,
    password: str,
    *,
    timezone: str | None = None,
    day_start_hour: int | None = None,
    default_currency: str = "VND",
) -> User:
    """Tạo user từ mật khẩu vừa gõ."""
    validate_email(email)
    validate_password(password)
    return create_user_with_password_hash(
        session,
        email,
        hash_password(password),
        timezone=timezone,
        day_start_hour=day_start_hour,
        default_currency=default_currency,
    )


def create_user_with_password_hash(
    session: Session,
    email: str,
    password_hash: str,
    *,
    timezone: str | None = None,
    day_start_hour: int | None = None,
    default_currency: str = "VND",
    email_verified_at: datetime | None = None,
    google_subject: str | None = None,
) -> User:
    """Tạo user và dữ liệu mặc định của user trong một transaction: lỗi ở đâu thì không tạo gì.

    Người gọi phải kiểm tra email và mật khẩu từ trước.
    """
    settings = get_settings()
    email = normalize_email(email)
    timezone = timezone or settings.timezone
    day_start_hour = settings.day_start_hour if day_start_hour is None else day_start_hour

    try:
        ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise UserError(f"Múi giờ không hợp lệ: {timezone!r}") from error
    if not 0 <= day_start_hour <= 23:
        raise UserError("Giờ cắt ngày phải từ 0 đến 23")
    if default_currency not in CURRENCY_DECIMALS:
        raise UserError(f"Loại tiền chưa hỗ trợ: {default_currency!r}")
    if get_user_by_email(session, email) is not None:
        raise EmailAlreadyRegisteredError("Email này đã được đăng ký")

    user = User(
        email=email,
        password_hash=password_hash,
        timezone=timezone,
        day_start_hour=day_start_hour,
        default_currency=default_currency,
        email_verified_at=email_verified_at,
        google_subject=google_subject,
    )
    session.add(user)
    try:
        try:
            session.flush()  # để có user.id cho các hook
        except IntegrityError as error:
            # Hai yêu cầu cùng email đến cùng lúc: cả hai qua được bước kiểm tra ở trên
            raise EmailAlreadyRegisteredError("Email này đã được đăng ký") from error
        for hook in _user_created_hooks:
            hook(session, user)
        session.commit()
    except Exception:
        session.rollback()
        raise
    session.refresh(user)
    return user


def get_user(session: Session, user_id: int) -> User | None:
    return session.get(User, user_id)


def get_user_by_email(session: Session, email: str) -> User | None:
    return session.exec(select(User).where(User.email == normalize_email(email))).first()


def list_users(session: Session) -> list[User]:
    """Mọi tài khoản, cũ nhất trước. Chỉ dùng cho trang quản trị, nơi đã kiểm tra quyền admin."""
    return list(session.exec(select(User).order_by(col(User.created_at), col(User.id))).all())


def clean_display_name(display_name: str) -> str | None:
    """Gọn khoảng trắng; để trống là None, tức dùng phần trước @ của email."""
    name = " ".join(display_name.replace("\0", " ").split())
    if len(name) > 40:
        raise InvalidDisplayNameError(f"Tên dài {len(name)} ký tự, tối đa 40 ký tự")
    return name or None


def grant_admin(session: Session, email: str) -> User:
    """Nâng một tài khoản có sẵn thành admin. Tài khoản đã là admin thì giữ nguyên."""
    user = get_user_by_email(session, email)
    if user is None:
        raise UserNotFoundError("Không có tài khoản nào dùng email này")
    user.is_admin = True
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def authenticate(session: Session, email: str, password: str) -> User | None:
    """Trả về user nếu email và mật khẩu đúng, ngược lại None.

    Sai email hay sai mật khẩu đều trả None và tốn cùng thời gian, để không lộ email nào tồn tại.
    Chỉ người gõ đúng mật khẩu mới được biết tài khoản đang bị khóa (`AccountLockedError`).
    """
    user = get_user_by_email(session, email)
    if user is None or not user.has_password:
        verify_password(DUMMY_PASSWORD_HASH, password)
        return None
    if not verify_password(user.password_hash, password):
        return None
    if user.locked_at is not None:
        raise AccountLockedError("Tài khoản này đang bị khóa. Hãy liên hệ người quản trị")
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
        session.add(user)
        session.commit()
        session.refresh(user)
    return user


def logical_today_for(user: User, now: datetime | None = None) -> date:
    """ "Hôm nay" của user theo múi giờ và giờ cắt ngày của chính họ."""
    return logical_date(now or utc_now(), user.timezone, user.day_start_hour)


def has_day_started(user: User, day: date, now: datetime | None = None) -> bool:
    """Ngày này là hôm nay hoặc đã qua. Ngày trước năm 2000 chắc chắn là gõ nhầm nên không nhận."""
    return date(2000, 1, 1) <= day <= logical_today_for(user, now)
