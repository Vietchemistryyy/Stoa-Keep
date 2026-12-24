"""Trang đăng ký, đăng nhập, đổi mật khẩu và đăng xuất.

Logic nằm ở `core.users` và `core.sessions`, ở đây chỉ có HTTP.
"""

from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from stoa_keep.core.auth import (
    SESSION_COOKIE_NAME,
    AuthenticatedUser,
    DatabaseSession,
    OptionalUser,
    safe_next_path,
)
from stoa_keep.core.clock import as_utc
from stoa_keep.core.config import get_settings
from stoa_keep.core.email import EmailDeliveryError, send_email
from stoa_keep.core.login_attempts import (
    TooManyLoginAttemptsError,
    create_device_token,
    forget_login_attempts,
    register_login_attempt,
)
from stoa_keep.core.login_throttle import password_check_throttle, signup_throttle
from stoa_keep.core.passwords import MIN_PASSWORD_LENGTH
from stoa_keep.core.pending_signups import (
    PendingSignup,
    PendingSignupError,
    cancel_pending_signup,
    confirm_signup,
    find_pending_signup,
    renew_signup_code,
    start_pending_signup,
)
from stoa_keep.core.sessions import (
    WrongPasswordError,
    change_password,
    create_session,
    delete_session,
)
from stoa_keep.core.site_settings import is_signup_allowed
from stoa_keep.core.users import (
    AccountLockedError,
    EmailAlreadyRegisteredError,
    InvalidEmailError,
    InvalidPasswordError,
    User,
    authenticate,
    create_user,
    validate_email,
    validate_password,
)
from stoa_keep.web.account_emails import send_welcome_email, verification_email
from stoa_keep.web.templating import templates

router = APIRouter(tags=["auth"])

# Cùng một câu cho sai email và sai mật khẩu, để không lộ email nào có tài khoản
LOGIN_FAILED_MESSAGE = "Email hoặc mật khẩu không đúng."

# Cookie nhận ra thiết bị từng đăng nhập đúng, đặt lúc đăng nhập và đọc ở lần đăng nhập sau
DEVICE_COOKIE_NAME = "stoa_known_device"

# Cookie nối trình duyệt với lần đăng ký đang chờ nhập mã
PENDING_SIGNUP_COOKIE_NAME = "stoa_pending_signup"


def client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def login_page(
    request: Request,
    session: DatabaseSession,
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
            "allows_signup": is_signup_allowed(session),
            "allows_google_sign_in": get_settings().allows_google_sign_in,
            "can_recover_password": get_settings().sends_email,
            # Đăng xuất thì cookie bị xóa, nên còn cookie mà phải vào đây là phiên đã hết
            "has_expired_session": SESSION_COOKIE_NAME in request.cookies,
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
            "allows_google_sign_in": get_settings().allows_google_sign_in,
        },
        status_code=status,
    )


def _password_page(
    request: Request, user: User, errors: dict[str, str] | None = None, status: int = 200
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "password.html",
        {
            "user": user,
            "errors": errors or {},
            "min_password_length": MIN_PASSWORD_LENGTH,
            "can_recover_password": get_settings().sends_email,
        },
        status_code=status,
    )


def start_session(session: DatabaseSession, user: User, next_path: str) -> RedirectResponse:
    """Tạo phiên đăng nhập, gắn cookie và chuyển tới trang tiếp theo."""
    token = create_session(session, user)
    settings = get_settings()
    response = RedirectResponse(next_path, status_code=303)
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        # Hạn thật nằm ở database và được dời mỗi lần dùng app. Cookie chỉ cần sống lâu hơn hạn đó;
        # 400 ngày là mức tối đa trình duyệt cho phép.
        max_age=400 * 24 * 3600,
        httponly=True,  # JavaScript không đọc được cookie, giảm hại khi bị XSS
        secure=settings.env != "development",  # chỉ gửi qua HTTPS, trừ máy local
        samesite="lax",  # trang khác không gửi kèm cookie khi POST tới app, chặn phần lớn CSRF
    )
    # Không xóa khi đăng xuất. Cookie này không đăng nhập được, chỉ cho thiết bị quen lượt thử riêng
    response.set_cookie(
        DEVICE_COOKIE_NAME,
        create_device_token(user.email),
        max_age=365 * 24 * 3600,
        path="/login",
        httponly=True,
        secure=settings.env != "development",
        samesite="lax",
    )
    return response


@router.get("/login", response_class=HTMLResponse)
def login_form(
    request: Request, user: OptionalUser, session: DatabaseSession, next: str | None = None
) -> Response:
    """Trang đăng nhập; đã đăng nhập thì chuyển thẳng tới trang muốn vào."""
    next_path = safe_next_path(next)
    if user is not None:
        return RedirectResponse(next_path, status_code=303)
    return login_page(request, session, next_path)


@router.post("/login")
def login(
    request: Request,
    session: DatabaseSession,
    email: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    next: Annotated[str, Form()] = "/",
) -> Response:
    next_path = safe_next_path(next)
    errors: dict[str, str] = {}
    if not email.strip():
        errors |= {"email": "Bạn chưa nhập email."}
    if not password:
        errors |= {"password": "Bạn chưa nhập mật khẩu."}
    if errors:
        return login_page(request, session, next_path, errors, email, status=400)

    client_ip = client_key(request)
    device_token = request.cookies.get(DEVICE_COOKIE_NAME)
    try:
        register_login_attempt(session, client_ip, email, device_token)
        user = authenticate(session, email, password)
    except TooManyLoginAttemptsError as error:
        return login_page(request, session, next_path, {"form": f"{error}."}, email, status=429)
    except AccountLockedError as error:
        # Chỉ người gõ đúng mật khẩu mới tới đây, nên không tính là một lần dò
        forget_login_attempts(session, client_ip, email, device_token)
        return login_page(request, session, next_path, {"form": f"{error}."}, email, status=403)
    if user is None:
        # Đặt dưới ô mật khẩu cho dễ thấy, nhưng câu chữ vẫn không nói sai ở ô nào
        errors = {"password": LOGIN_FAILED_MESSAGE}
        return login_page(request, session, next_path, errors, email, status=400)

    forget_login_attempts(session, client_ip, email, device_token)
    return start_session(session, user, next_path)


def _require_signup_enabled(session: DatabaseSession) -> None:
    """Trả 404 khi đăng ký đang tắt, như thể trang không tồn tại."""
    if not is_signup_allowed(session):
        raise HTTPException(status_code=404)


@router.get("/signup", response_class=HTMLResponse)
def signup_form(
    request: Request, user: OptionalUser, session: DatabaseSession, expired: bool = False
) -> Response:
    """Trang tạo tài khoản; đã đăng nhập thì chuyển về trang chủ. `?expired=true` khi vừa gửi mã
    mà lần đăng ký đang chờ không còn nữa."""
    _require_signup_enabled(session)
    if user is not None:
        return RedirectResponse("/", status_code=303)
    errors = {"form": "Lần đăng ký trước đã hết hạn. Hãy đăng ký lại."} if expired else None
    return _signup_page(request, errors)


def new_password_errors(password: str, password_confirmation: str) -> dict[str, str]:
    """Kiểm tra ô mật khẩu mới và ô nhập lại, dùng chung cho đăng ký, đổi và đặt lại mật khẩu."""
    errors = {}
    try:
        validate_password(password)
    except InvalidPasswordError as error:
        errors["password"] = f"{error}."
    if password and not password_confirmation:
        errors |= {"password_confirmation": "Bạn chưa nhập lại mật khẩu."}
    elif password != password_confirmation:
        errors |= {"password_confirmation": "Hai lần nhập mật khẩu không khớp."}
    return errors


def _signup_errors(email: str, password: str, password_confirmation: str) -> dict[str, str]:
    """Kiểm tra mọi ô cùng lúc, để người dùng sửa một lần thay vì gặp từng lỗi một."""
    errors = new_password_errors(password, password_confirmation)
    try:
        validate_email(email)
    except InvalidEmailError as error:
        errors["email"] = f"{error}."
    return errors


@router.post("/signup")
def signup(
    request: Request,
    session: DatabaseSession,
    email: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    password_confirmation: Annotated[str, Form()] = "",
) -> Response:
    """Gửi mã xác minh tới email rồi chuyển sang trang nhập mã; tài khoản chưa được tạo ở đây.

    App chưa cấu hình gửi thư thì tạo tài khoản và đăng nhập luôn.
    """
    _require_signup_enabled(session)
    client_ip = client_key(request)
    if signup_throttle.is_locked(client_ip):
        errors = {"form": "Bạn đã thử đăng ký quá nhiều lần. Hãy thử lại sau 15 phút."}
        return _signup_page(request, errors, email, status=429)

    errors = _signup_errors(email, password, password_confirmation)
    if errors:
        return _signup_page(request, errors, email, status=400)
    # Chỉ tính những lần chạm tới database: gõ sai định dạng thì không bị khóa
    signup_throttle.record_failure(client_ip)
    try:
        if get_settings().sends_email:
            return _send_first_code(session, email, password)
        user = create_user(session, email, password)
    except EmailAlreadyRegisteredError as error:
        errors["email"] = f"{error}. Hãy đăng nhập hoặc dùng email khác."
        return _signup_page(request, errors, email, status=400)
    except PendingSignupError as error:
        return _signup_page(request, {"form": f"{error}."}, email, status=429)
    except EmailDeliveryError:
        errors["form"] = "Chưa gửi được thư tới email này. Hãy kiểm tra lại email rồi thử lại."
        return _signup_page(request, errors, email, status=502)
    return start_session(session, user, "/")


def _send_first_code(session: DatabaseSession, email: str, password: str) -> RedirectResponse:
    """Giữ lại thông tin đăng ký, gửi mã, rồi chuyển sang trang nhập mã."""
    token, code = start_pending_signup(session, email, password)
    try:
        send_email(verification_email(email, code))
    except EmailDeliveryError:
        cancel_pending_signup(session, token)
        raise
    response = RedirectResponse("/signup/verify", status_code=303)
    response.set_cookie(
        PENDING_SIGNUP_COOKIE_NAME,
        token,
        max_age=3600,
        path="/signup",
        httponly=True,
        secure=not get_settings().is_local,
        samesite="lax",
    )
    return response


def _verification_page(
    request: Request,
    pending: PendingSignup,
    errors: dict[str, str] | None = None,
    status: int = 200,
) -> HTMLResponse:
    """Dựng trang nhập mã; `errors` có khóa `code` (dưới ô mã) và `resend` (dưới nút gửi lại)."""
    return templates.TemplateResponse(
        request,
        "signup_verify.html",
        {
            "email": pending.email,
            "code_sent_at": as_utc(pending.code_sent_at).astimezone(
                ZoneInfo(get_settings().timezone)
            ),
            "errors": errors or {},
        },
        status_code=status,
    )


@router.get("/signup/verify", response_class=HTMLResponse)
def signup_verification_form(request: Request, session: DatabaseSession) -> Response:
    """Trang nhập mã; không có lần đăng ký nào đang chờ thì quay lại trang đăng ký."""
    _require_signup_enabled(session)
    pending = find_pending_signup(session, request.cookies.get(PENDING_SIGNUP_COOKIE_NAME))
    if pending is None:
        return RedirectResponse("/signup", status_code=303)
    return _verification_page(request, pending)


@router.post("/signup/verify")
def verify_signup(
    request: Request,
    session: DatabaseSession,
    background_tasks: BackgroundTasks,
    code: Annotated[str, Form()] = "",
) -> Response:
    """Đúng mã thì tạo tài khoản, đăng nhập luôn và gửi thư chào mừng."""
    _require_signup_enabled(session)
    pending = find_pending_signup(session, request.cookies.get(PENDING_SIGNUP_COOKIE_NAME))
    if pending is None:
        return RedirectResponse("/signup?expired=true", status_code=303)
    try:
        user = confirm_signup(session, pending, code)
    except (PendingSignupError, EmailAlreadyRegisteredError) as error:
        return _verification_page(request, pending, {"code": f"{error}."}, status=400)
    # Gửi sau khi đã trả lời trình duyệt, để người dùng không phải chờ
    background_tasks.add_task(send_welcome_email, user.email, str(request.base_url))
    response = start_session(session, user, "/")
    response.delete_cookie(PENDING_SIGNUP_COOKIE_NAME, path="/signup")
    return response


@router.post("/signup/resend")
def resend_signup_code(request: Request, session: DatabaseSession) -> Response:
    """Gửi mã mới; mã cũ hết tác dụng."""
    _require_signup_enabled(session)
    pending = find_pending_signup(session, request.cookies.get(PENDING_SIGNUP_COOKIE_NAME))
    if pending is None:
        return RedirectResponse("/signup?expired=true", status_code=303)
    try:
        code = renew_signup_code(session, pending)
        send_email(verification_email(pending.email, code))
    except PendingSignupError as error:
        return _verification_page(request, pending, {"resend": f"{error}."}, status=429)
    except EmailDeliveryError:
        errors = {"resend": "Chưa gửi được thư. Hãy đợi một phút rồi thử lại."}
        return _verification_page(request, pending, errors, status=502)
    return RedirectResponse("/signup/verify", status_code=303)


@router.get("/password", response_class=HTMLResponse)
def password_form(request: Request, user: AuthenticatedUser) -> HTMLResponse:
    """Trang đổi mật khẩu; người đang dùng mật khẩu tạm luôn bị đưa về đây."""
    return _password_page(request, user)


@router.post("/password")
def update_password(
    request: Request,
    user: AuthenticatedUser,
    session: DatabaseSession,
    current_password: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    password_confirmation: Annotated[str, Form()] = "",
) -> Response:
    """Đổi mật khẩu, đăng xuất mọi thiết bị rồi đăng nhập lại ở thiết bị này."""
    throttle_key = str(user.id)
    if password_check_throttle.is_locked(throttle_key):
        errors = {"form": "Bạn đã nhập sai mật khẩu quá nhiều lần. Hãy thử lại sau 15 phút."}
        return _password_page(request, user, errors, status=429)

    errors = new_password_errors(password, password_confirmation)
    if not current_password:
        errors |= {"current_password": "Bạn chưa nhập mật khẩu hiện tại."}
    if errors:
        return _password_page(request, user, errors, status=400)
    try:
        change_password(session, user, current_password, password)
    except WrongPasswordError as error:
        password_check_throttle.record_failure(throttle_key)
        errors = {"current_password": f"{error}."}
        return _password_page(request, user, errors, status=400)
    except InvalidPasswordError as error:
        return _password_page(request, user, {"password": f"{error}."}, status=400)
    password_check_throttle.reset(throttle_key)
    return start_session(session, user, "/")


@router.post("/logout")
def logout(request: Request, session: DatabaseSession) -> RedirectResponse:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        delete_session(session, token)
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(SESSION_COOKIE_NAME)
    return response
