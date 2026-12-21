"""Trang đăng nhập và đăng xuất. Logic nằm ở `core.users` và `core.sessions`, ở đây chỉ có HTTP."""

from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from stoa_keep.core.auth import SESSION_COOKIE_NAME, DatabaseSession, safe_next_path
from stoa_keep.core.config import get_settings
from stoa_keep.core.login_throttle import login_throttle
from stoa_keep.core.sessions import create_session, delete_session
from stoa_keep.core.users import authenticate
from stoa_keep.web.templating import templates

router = APIRouter(tags=["auth"])

# Cùng một câu cho sai email và sai mật khẩu, để không lộ email nào có tài khoản
LOGIN_FAILED_MESSAGE = "Email hoặc mật khẩu không đúng."
LOCKED_MESSAGE = "Đăng nhập sai quá nhiều lần. Hãy thử lại sau 15 phút."


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _login_page(request: Request, next_path: str, error: str | None = None, status: int = 200):
    return templates.TemplateResponse(
        request,
        "login.html",
        {"next_path": next_path, "error": error},
        status_code=status,
    )


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request, next: str | None = None):
    return _login_page(request, safe_next_path(next))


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
        return _login_page(request, next_path, LOCKED_MESSAGE, status=429)

    user = authenticate(session, email, password)
    if user is None:
        login_throttle.record_failure(client_key)
        return _login_page(request, next_path, LOGIN_FAILED_MESSAGE, status=400)

    login_throttle.reset(client_key)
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


@router.post("/logout")
def logout(request: Request, session: DatabaseSession):
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        delete_session(session, token)
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(SESSION_COOKIE_NAME)
    return response
