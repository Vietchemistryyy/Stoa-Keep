"""Dependency FastAPI để biết ai đang gửi request (CORE-01).

Route cần đăng nhập khai báo `user: CurrentUser`. Chưa đăng nhập thì `LoginRequiredError` được ném
ra và `main.py` biến nó thành chuyển hướng về `/login`.
"""

from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlmodel import Session

from stoa_keep.core.appearance import appearance_of
from stoa_keep.core.db import get_session
from stoa_keep.core.sessions import get_user_for_token
from stoa_keep.core.users import User

SESSION_COOKIE_NAME = "stoa_session"


class LoginRequiredError(Exception):
    def __init__(self, next_path: str) -> None:
        self.next_path = next_path


class PasswordChangeRequiredError(Exception):
    """User đang dùng mật khẩu tạm, phải đổi xong mới vào được trang khác."""


def get_authenticated_user(
    request: Request, session: Annotated[Session, Depends(get_session)]
) -> User:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    user = get_user_for_token(session, token) if token else None
    if user is None:
        query = f"?{request.url.query}" if request.url.query else ""
        raise LoginRequiredError(next_path=request.url.path + query)
    # Để template (base.html) biết đang đăng nhập mà không phải truyền tay vào mọi trang
    request.state.user = user
    request.state.appearance = appearance_of(user)
    request.state.own_inscription = user.own_inscription
    return user


# Chỉ dùng cho trang đổi mật khẩu; mọi trang khác dùng CurrentUser
AuthenticatedUser = Annotated[User, Depends(get_authenticated_user)]


def get_current_user(user: AuthenticatedUser) -> User:
    if user.must_change_password:
        raise PasswordChangeRequiredError
    return user


def get_optional_user(
    request: Request, session: Annotated[Session, Depends(get_session)]
) -> User | None:
    """Cho trang mở cho cả khách (trang giới thiệu, đăng nhập, đăng ký): chưa đăng nhập là None."""
    try:
        return get_current_user(get_authenticated_user(request, session))
    except LoginRequiredError:
        return None


OptionalUser = Annotated[User | None, Depends(get_optional_user)]
CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_admin(user: CurrentUser) -> User:
    """Cho trang quản trị: không phải admin thì trả 404, như thể trang không tồn tại."""
    if not user.is_admin:
        raise HTTPException(status_code=404)
    return user


CurrentAdmin = Annotated[User, Depends(get_current_admin)]
DatabaseSession = Annotated[Session, Depends(get_session)]


def safe_next_path(next_path: str | None) -> str:
    """Chỉ cho chuyển hướng về đường dẫn nội bộ, chặn `?next=https://trang-gia-mao.com`."""
    if not next_path or not next_path.startswith("/") or next_path.startswith("//"):
        return "/"
    if "\\" in next_path:
        return "/"
    return next_path
