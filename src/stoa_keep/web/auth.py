"""Trang đăng ký, đăng nhập và đăng xuất.

Logic nằm ở `core.users` và `core.sessions`, ở đây chỉ có HTTP.
"""

from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from stoa_keep.core.auth import (
    SESSION_COOKIE_NAME,
    DatabaseSession,
    OptionalUser,
    safe_next_path,
)
from stoa_keep.core.config import get_settings
from stoa_keep.core.login_throttle import login_throttle, signup_throttle
from stoa_keep.core.passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from stoa_keep.core.sessions import create_session, delete_session
from stoa_keep.core.users import User, UserError, authenticate, create_user
from stoa_keep.web.templating import templates

router = APIRouter(tags=["auth"])

# Cùng một câu cho sai email và sai mật khẩu, để không lộ email nào có tài khoản
LOGIN_FAILED_MESSAGE = "Email hoặc mật khẩu không đúng."
LOCKED_MESSAGE = "Đăng nhập sai quá nhiều lần. Hãy thử lại sau 15 phút."


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _login_page(
    request: Request,
    next_path: str,
    error: str | None = None,
    email: str = "",
    status: int = 200,
) -> HTMLResponse:
    """Dựng trang đăng nhập; giữ lại email vừa gõ khi có lỗi."""
    return templates.TemplateResponse(
        request,
        "login.html",
        {
            "next_path": next_path,
            "error": error,
            "email": email,
            "allows_signup": get_settings().allows_signup,
        },
        status_code=status,
    )


def _signup_page(
    request: Request, error: str | None = None, email: str = "", status: int = 200
) -> HTMLResponse:
    """Dựng trang đăng ký; giữ lại email vừa gõ khi có lỗi, không bao giờ trả lại mật khẩu."""
    return templates.TemplateResponse(
        request,
        "signup.html",
        {
            "error": error,
            "email": email,
            "min_password_length": MIN_PASSWORD_LENGTH,
            "max_password_length": MAX_PASSWORD_LENGTH,
        },
        status_code=status,
    )


def _start_session(session: DatabaseSession, user: User, next_path: str) -> RedirectResponse:
    """Tạo phiên đăng nhập, gắn cookie và chuyển tới trang tiếp theo."""
    token = create_session(session, user)
    settings = get_settings()
    response = RedirectResponse(next_path, status_code=303)
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        max_age=settings.session_days * 24 * 3600,
        httponly=True,  # JavaScript không đọc được cookie, giảm hại khi bị XSS
        secure=settings.env != "development",  # chỉ gửi qua HTTPS, trừ máy local
        samesite="lax",  # trang khác không gửi kèm cookie khi POST tới app, chặn phần lớn CSRF
    )
    return response


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request, user: OptionalUser, next: str | None = None) -> Response:
    """Trang đăng nhập; đã đăng nhập thì chuyển thẳng tới trang muốn vào."""
    next_path = safe_next_path(next)
    if user is not None:
        return RedirectResponse(next_path, status_code=303)
    return _login_page(request, next_path)


@router.post("/login")
def login(
    request: Request,
    session: DatabaseSession,
    email: Annotated[str, Form()],
    password: Annotated[str, Form()],
    next: Annotated[str, Form()] = "/",
):
    next_path = safe_next_path(next)
    client_key = _client_key(request)
    if login_throttle.is_locked(client_key):
        return _login_page(request, next_path, LOCKED_MESSAGE, email, status=429)

    user = authenticate(session, email, password)
    if user is None:
        login_throttle.record_failure(client_key)
        return _login_page(request, next_path, LOGIN_FAILED_MESSAGE, email, status=400)

    login_throttle.reset(client_key)
    return _start_session(session, user, next_path)


def _require_signup_enabled() -> None:
    """Trả 404 khi đăng ký đang tắt, như thể trang không tồn tại."""
    if not get_settings().allows_signup:
        raise HTTPException(status_code=404)


@router.get("/signup", response_class=HTMLResponse)
def signup_form(request: Request, user: OptionalUser) -> Response:
    """Trang tạo tài khoản; đã đăng nhập thì chuyển về trang chủ."""
    _require_signup_enabled()
    if user is not None:
        return RedirectResponse("/", status_code=303)
    return _signup_page(request)


@router.post("/signup")
def signup(
    request: Request,
    session: DatabaseSession,
    email: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    password_confirmation: Annotated[str, Form()] = "",
) -> Response:
    """Tạo tài khoản rồi đăng nhập luôn, không bắt nhập lại thông tin vừa gõ."""
    _require_signup_enabled()
    client_key = _client_key(request)
    if signup_throttle.is_locked(client_key):
        return _signup_page(
            request, "Bạn đã thử đăng ký quá nhiều lần. Hãy thử lại sau 15 phút.", email, status=429
        )
    signup_throttle.record_failure(client_key)

    if password != password_confirmation:
        return _signup_page(request, "Hai lần nhập mật khẩu không khớp.", email, status=400)
    try:
        user = create_user(session, email, password)
    except UserError as error:
        return _signup_page(request, f"{error}.", email, status=400)
    return _start_session(session, user, "/")


@router.post("/logout")
def logout(request: Request, session: DatabaseSession):
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        delete_session(session, token)
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(SESSION_COOKIE_NAME)
    return response
