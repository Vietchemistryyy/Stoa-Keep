"""Trang quên mật khẩu và trang xác minh email của tài khoản có từ trước (CORE-18, ADR-0032).

Logic nằm ở `core.account_codes`. App chưa cấu hình gửi thư thì mọi trang ở đây trả 404.
"""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from stoa_keep.core.account_codes import (
    WrongAccountCodeError,
    create_account_code,
    find_recoverable_user,
    reset_password_with_code,
    verify_email_with_code,
)
from stoa_keep.core.auth import CurrentUser, DatabaseSession
from stoa_keep.core.config import get_settings
from stoa_keep.core.email import EmailDeliveryError, send_email
from stoa_keep.core.login_throttle import (
    code_email_throttle,
    code_entry_throttle,
    code_request_throttle,
)
from stoa_keep.core.passwords import MIN_PASSWORD_LENGTH
from stoa_keep.core.users import InvalidEmailError, User, normalize_email, validate_email
from stoa_keep.web.account_emails import email_verification_email, send_password_reset_email
from stoa_keep.web.auth import client_key, new_password_errors, start_session
from stoa_keep.web.templating import templates

# Cookie điền sẵn email ở trang nhập mã, để email không nằm trong địa chỉ trang và log
RESET_EMAIL_COOKIE_NAME = "stoa_reset_email"


def _require_email_delivery() -> None:
    if not get_settings().sends_email:
        raise HTTPException(status_code=404)


router = APIRouter(tags=["account codes"], dependencies=[Depends(_require_email_delivery)])


def _forgot_password_page(
    request: Request, errors: dict[str, str] | None = None, email: str = "", status: int = 200
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "forgot_password.html",
        {"errors": errors or {}, "email": email},
        status_code=status,
    )


def _reset_password_page(
    request: Request, email: str, errors: dict[str, str] | None = None, status: int = 200
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "reset_password.html",
        {"errors": errors or {}, "email": email, "min_password_length": MIN_PASSWORD_LENGTH},
        status_code=status,
    )


def _verify_email_page(
    request: Request, user: User, errors: dict[str, str] | None = None, status: int = 200
) -> HTMLResponse:
    """`errors` có khóa `code` (dưới ô mã) và `resend` (dưới nút gửi lại)."""
    return templates.TemplateResponse(
        request,
        "verify_email.html",
        {"user": user, "errors": errors or {}},
        status_code=status,
    )


@router.get("/forgot-password", response_class=HTMLResponse)
def forgot_password_form(request: Request) -> HTMLResponse:
    return _forgot_password_page(request)


@router.post("/forgot-password")
def request_reset_code(
    request: Request,
    session: DatabaseSession,
    background_tasks: BackgroundTasks,
    email: Annotated[str, Form()] = "",
) -> Response:
    """Email nào cũng được trả lời như nhau, để không lộ ai có tài khoản."""
    try:
        validate_email(email)
    except InvalidEmailError as error:
        return _forgot_password_page(request, {"email": f"{error}."}, email, status=400)
    email = normalize_email(email)
    if code_request_throttle.is_locked(client_key(request)):
        errors = {"form": "Bạn đã xin mã quá nhiều lần. Hãy thử lại sau 15 phút."}
        return _forgot_password_page(request, errors, email, status=429)
    code_request_throttle.record_failure(client_key(request))
    if code_email_throttle.is_locked(email):
        errors = {"form": "Email này đã được xin mã quá nhiều lần. Hãy thử lại sau một giờ."}
        return _forgot_password_page(request, errors, email, status=429)
    code_email_throttle.record_failure(email)

    user = find_recoverable_user(session, email)
    if user is not None:
        # Gửi sau khi đã trả lời, nếu không thời gian chờ để lộ email này có tài khoản
        background_tasks.add_task(
            send_password_reset_email, user.email, create_account_code(user, "reset-password")
        )
    response = RedirectResponse("/forgot-password/reset", status_code=303)
    response.set_cookie(
        RESET_EMAIL_COOKIE_NAME,
        email.encode().hex(),  # email có thể có dấu, mà cookie chỉ nhận ASCII
        max_age=1800,
        path="/forgot-password",
        httponly=True,
        secure=not get_settings().is_local,
        samesite="lax",
    )
    return response


@router.get("/forgot-password/reset", response_class=HTMLResponse)
def reset_password_form(request: Request) -> HTMLResponse:
    """Mở được cả khi không có cookie, ví dụ xin mã trên máy này rồi nhập trên máy khác."""
    try:
        email = bytes.fromhex(request.cookies.get(RESET_EMAIL_COOKIE_NAME, "")).decode()
    except ValueError:
        email = ""  # cookie bị sửa
    return _reset_password_page(request, email)


@router.post("/forgot-password/reset")
def reset_forgotten_password(
    request: Request,
    session: DatabaseSession,
    email: Annotated[str, Form()] = "",
    code: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    password_confirmation: Annotated[str, Form()] = "",
) -> Response:
    """Đúng mã thì đổi mật khẩu, đăng xuất mọi thiết bị rồi đăng nhập ở thiết bị này."""
    errors = new_password_errors(password, password_confirmation)
    if not email.strip():
        errors |= {"email": "Bạn chưa nhập email."}
    if not code.strip():
        errors |= {"code": "Bạn chưa nhập mã."}
    if errors:
        return _reset_password_page(request, email, errors, status=400)
    if code_entry_throttle.is_locked(client_key(request)):
        errors = {"form": "Bạn đã nhập sai mã quá nhiều lần. Hãy thử lại sau 15 phút."}
        return _reset_password_page(request, email, errors, status=429)
    try:
        user = reset_password_with_code(session, email, code, password)
    except WrongAccountCodeError as error:
        code_entry_throttle.record_failure(client_key(request))
        errors = {"code": f"{error}. Hãy xem lại thư mới nhất, hoặc xin mã mới."}
        return _reset_password_page(request, email, errors, status=400)
    response = start_session(session, user, "/")
    response.delete_cookie(RESET_EMAIL_COOKIE_NAME, path="/forgot-password")
    return response


@router.get("/profile/email", response_class=HTMLResponse)
def verify_email_form(request: Request, user: CurrentUser) -> Response:
    if user.email_verified_at is not None:
        return RedirectResponse("/profile", status_code=303)
    return _verify_email_page(request, user)


@router.post("/profile/email/code")
def send_email_verification_code(request: Request, user: CurrentUser) -> Response:
    if user.email_verified_at is not None:
        return RedirectResponse("/profile", status_code=303)
    if code_email_throttle.is_locked(user.email):
        errors = {"resend": "Email này đã nhận quá nhiều mã. Hãy thử lại sau một giờ."}
        return _verify_email_page(request, user, errors, status=429)
    code_email_throttle.record_failure(user.email)
    try:
        send_email(email_verification_email(user.email, create_account_code(user, "verify-email")))
    except EmailDeliveryError:
        errors = {"resend": "Chưa gửi được thư. Hãy đợi một phút rồi thử lại."}
        return _verify_email_page(request, user, errors, status=502)
    return RedirectResponse("/profile/email", status_code=303)


@router.post("/profile/email")
def verify_email(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    code: Annotated[str, Form()] = "",
) -> Response:
    if user.email_verified_at is not None:
        return RedirectResponse("/profile", status_code=303)
    if not code.strip():
        return _verify_email_page(request, user, {"code": "Bạn chưa nhập mã."}, status=400)
    if code_entry_throttle.is_locked(client_key(request)):
        errors = {"code": "Bạn đã nhập sai mã quá nhiều lần. Hãy thử lại sau 15 phút."}
        return _verify_email_page(request, user, errors, status=429)
    try:
        verify_email_with_code(session, user, code)
    except WrongAccountCodeError as error:
        code_entry_throttle.record_failure(client_key(request))
        errors = {"code": f"{error}. Hãy xem lại thư mới nhất."}
        return _verify_email_page(request, user, errors, status=400)
    return RedirectResponse("/profile", status_code=303)
