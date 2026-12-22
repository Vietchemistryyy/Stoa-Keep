"""Việc admin làm được với tài khoản khác, và nhật ký ghi lại các việc đó (CORE-08, ADR-0010).

Mỗi thao tác và dòng nhật ký của nó nằm trong cùng một transaction: không có thao tác nào thiếu nhật
ký. Admin không thao tác lên chính mình, nên hệ thống luôn còn ít nhất một admin dùng được.
"""

import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, Index, func, or_
from sqlmodel import Field, Session, SQLModel, select

from stoa_keep.core.clock import utc_now
from stoa_keep.core.db import id_field
from stoa_keep.core.passwords import hash_password
from stoa_keep.core.sessions import delete_all_sessions
from stoa_keep.core.site_settings import SiteSettings
from stoa_keep.core.users import EMAIL_MAX_LENGTH, User, UserError, UserNotFoundError


class AdminActionType(StrEnum):
    RESET = "reset_password"
    LOCK_ACCOUNT = "lock_account"
    UNLOCK_ACCOUNT = "unlock_account"
    DELETE_ACCOUNT = "delete_account"
    OPEN_SIGNUP = "open_signup"
    CLOSE_SIGNUP = "close_signup"


class AdminAction(SQLModel, table=True):
    """Nhật ký thao tác. Lưu email thay vì khóa ngoại để còn lại khi tài khoản bị xóa."""

    __tablename__ = "admin_action"
    __table_args__ = (
        CheckConstraint(
            "action IN ('reset_password', 'lock_account', 'unlock_account', 'delete_account',"
            " 'open_signup', 'close_signup')",
            name="admin_action_action_known",
        ),
        Index("admin_action_created_at_idx", "created_at"),
    )

    id: int | None = id_field()
    created_at: datetime = Field(sa_type=DateTime(timezone=True), nullable=False)
    admin_email: str = Field(max_length=EMAIL_MAX_LENGTH, nullable=False)
    action: str = Field(max_length=30, nullable=False)
    target_email: str | None = Field(default=None, max_length=EMAIL_MAX_LENGTH)


class AdminRequiredError(UserError):
    """Người thao tác không còn là admin, hoặc vừa bị khóa."""


class OwnAccountError(UserError):
    pass


@dataclass(frozen=True)
class AccountStatistics:
    total: int
    created_last_30_days: int
    active_last_7_days: int
    locked: int


def _load_target(session: Session, admin: User, target_id: int) -> User:
    """Đọc lại tài khoản cần thao tác và giữ khóa dòng tới khi commit.

    Khóa luôn dòng của mọi admin, để hai admin khóa hoặc xóa nhau cùng lúc thì người đến sau thấy
    mình đã mất quyền, và hệ thống không rơi vào cảnh không còn admin nào.
    """
    admin_id = admin.id
    accounts = {
        user.id: user
        for user in session.exec(
            select(User)
            .where(or_(User.id == target_id, User.is_admin))
            .order_by(User.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    }
    current_admin = accounts.get(admin_id)
    if current_admin is None or not current_admin.is_admin or current_admin.locked_at is not None:
        raise AdminRequiredError("Bạn không còn quyền quản trị")
    if target_id not in accounts:
        raise UserNotFoundError("Không có tài khoản này")
    if target_id == admin_id:
        raise OwnAccountError("Không thể thao tác lên tài khoản của chính mình")
    return accounts[target_id]


def _record(
    session: Session,
    admin: User,
    action: AdminActionType,
    now: datetime | None,
    target: User | None = None,
) -> None:
    session.add(
        AdminAction(
            created_at=now or utc_now(),
            admin_email=admin.email,
            action=action,
            target_email=target.email if target else None,
        )
    )


def reset_password(
    session: Session, admin: User, target_id: int, now: datetime | None = None
) -> str:
    """Đặt mật khẩu tạm và đăng xuất mọi thiết bị của tài khoản đó.

    Mật khẩu tạm chỉ được trả về ở đây một lần, database chỉ giữ hash. Bỏ các ký tự dễ đọc nhầm
    (0 và o, 1 và l, i) vì admin có thể phải đọc nó qua điện thoại.
    """
    target = _load_target(session, admin, target_id)
    temporary_password = "-".join(
        "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(4))
        for _ in range(4)
    )
    target.password_hash = hash_password(temporary_password)
    target.must_change_password = True
    session.add(target)
    _record(session, admin, AdminActionType.RESET, now, target)
    delete_all_sessions(session, target_id)  # commit luôn các thay đổi ở trên
    return temporary_password


def lock_account(
    session: Session, admin: User, target_id: int, now: datetime | None = None
) -> None:
    """Đăng xuất ngay mọi thiết bị và chặn đăng nhập lại. Dữ liệu giữ nguyên."""
    target = _load_target(session, admin, target_id)
    if target.locked_at is not None:
        session.rollback()
        return
    target.locked_at = now or utc_now()
    session.add(target)
    _record(session, admin, AdminActionType.LOCK_ACCOUNT, now, target)
    delete_all_sessions(session, target_id)  # commit luôn các thay đổi ở trên


def unlock_account(
    session: Session, admin: User, target_id: int, now: datetime | None = None
) -> None:
    target = _load_target(session, admin, target_id)
    if target.locked_at is None:
        session.rollback()
        return
    target.locked_at = None
    session.add(target)
    _record(session, admin, AdminActionType.UNLOCK_ACCOUNT, now, target)
    session.commit()


def delete_account(
    session: Session, admin: User, target_id: int, now: datetime | None = None
) -> None:
    """Xóa hẳn tài khoản; database tự xóa theo mọi dữ liệu của user đó (ADR-0007)."""
    target = _load_target(session, admin, target_id)
    _record(session, admin, AdminActionType.DELETE_ACCOUNT, now, target)
    session.delete(target)
    session.commit()


def set_signup_allowed(
    session: Session, admin: User, allowed: bool, now: datetime | None = None
) -> None:
    """Mở hoặc đóng đăng ký cho cả hệ thống, có tác dụng ngay và thay cho cấu hình của máy chủ."""
    site_settings = session.get(SiteSettings, 1) or SiteSettings(allows_signup=allowed)
    site_settings.allows_signup = allowed
    session.add(site_settings)
    action = AdminActionType.OPEN_SIGNUP if allowed else AdminActionType.CLOSE_SIGNUP
    _record(session, admin, action, now)
    session.commit()


def list_recent_actions(session: Session, limit: int = 20) -> list[AdminAction]:
    """Các thao tác gần nhất, mới nhất trước."""
    return list(
        session.exec(
            select(AdminAction)
            .order_by(AdminAction.created_at.desc(), AdminAction.id.desc())
            .limit(limit)
        ).all()
    )


def get_account_statistics(session: Session, now: datetime | None = None) -> AccountStatistics:
    """Chỉ đếm tài khoản, không đọc dữ liệu riêng của ai."""
    now = now or utc_now()

    def count(*conditions) -> int:
        return session.exec(select(func.count()).select_from(User).where(*conditions)).one()

    return AccountStatistics(
        total=count(),
        created_last_30_days=count(User.created_at >= now - timedelta(days=30)),
        active_last_7_days=count(User.last_active_at >= now - timedelta(days=7)),
        locked=count(User.locked_at.is_not(None)),
    )
