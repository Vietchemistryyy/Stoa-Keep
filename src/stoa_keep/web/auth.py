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
from stoa_keep.core.passwords import MIN_PASSWORD_LENGTH
from stoa_keep.core.sessions import create_session, delete_session
from stoa_keep.core.users import (
    EmailAlreadyRegisteredError,
    InvalidEmailError,
    InvalidPasswordError,
    User,
    authenticate,
    create_user,
    validate_email,
    validate_password,
)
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
    errors: dict[str, str] | None = None,
    email: str = "",
    status: int = 200,
) -> HTMLResponse:
    """Dựng trang đăng nhập; `errors` là thông báo theo tên ô, khóa `form` nằm dưới nút gửi."""
    return templates.TemplateResponse(
        request,
        "login.html",
        {
            "next_path": next_path,
            "errors": errors or {},
            "email": email,
            "allows_signup": get_settings().allows_signup,
        },
        status_code=status,
    )


def _signup_page(
    request: Request,
    errors: dict[str, str] | None = None,
    email: str = "",
    status: int = 200,
) -> HTMLResponse:
    """Dựng trang đăng ký; giữ lại email vừa gõ khi có lỗi, không bao giờ trả lại mật khẩu."""
    return templates.TemplateResponse(
        request,
        "signup.html",
        {
            "errors": errors or {},
            "email": email,
            "min_password_length": MIN_PASSWORD_LENGTH,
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
    email: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    next: Annotated[str, Form()] = "/",
):
    next_path = safe_next_path(next)
    client_key = _client_key(request)
    if login_throttle.is_locked(client_key):
        return _login_page(request, next_path, {"form": LOCKED_MESSAGE}, email, status=429)

    errors = {}
    if not email.strip():
        errors |= {"email": "Bạn chưa nhập email."}
    if not password:
        errors |= {"password": "Bạn chưa nhập mật khẩu."}
    if errors:
        return _login_page(request, next_path, errors, email, status=400)

    user = authenticate(session, email, password)
    if user is None:
        login_throttle.record_failure(client_key)
        # Đặt dưới ô mật khẩu cho dễ thấy, nhưng câu chữ vẫn không nói sai ở ô nào
        errors = {"password": LOGIN_FAILED_MESSAGE}
        return _login_page(request, next_path, errors, email, status=400)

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


def _signup_errors(email: str, password: str, password_confirmation: str) -> dict[str, str]:
    """Kiểm tra mọi ô cùng lúc, để người dùng sửa một lần thay vì gặp từng lỗi một."""
    errors = {}
    try:
        validate_email(email)
    except InvalidEmailError as error:
        errors["email"] = f"{error}."
    try:
        validate_password(password)
    except InvalidPasswordError as error:
        errors["password"] = f"{error}."
    if password and not password_confirmation:
        errors |= {"password_confirmation": "Bạn chưa nhập lại mật khẩu."}
    elif password != password_confirmation:
        errors |= {"password_confirmation": "Hai lần nhập mật khẩu không khớp."}
    return errors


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
        errors = {"form": "Bạn đã thử đăng ký quá nhiều lần. Hãy thử lại sau 15 phút."}
        return _signup_page(request, errors, email, status=429)

    errors = _signup_errors(email, password, password_confirmation)
    if errors:
        return _signup_page(request, errors, email, status=400)
    # Chỉ tính những lần chạm tới database: gõ sai định dạng thì không bị khóa
    signup_throttle.record_failure(client_key)
    try:
        user = create_user(session, email, password)
    except EmailAlreadyRegisteredError as error:
        errors["email"] = f"{error}. Hãy đăng nhập hoặc dùng email khác."
        return _signup_page(request, errors, email, status=400)
    return _start_session(session, user, "/")


@router.post("/logout")
def logout(request: Request, session: DatabaseSession):
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        delete_session(session, token)
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(SESSION_COOKIE_NAME)
    return response
