"""Các bước đăng nhập bằng Google (ADR-0033). Logic nằm ở `core.google_sign_in`."""

import hmac
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import BaseModel

from stoa_keep.core.auth import DatabaseSession, OptionalUser, safe_next_path
from stoa_keep.core.config import get_settings
from stoa_keep.core.google_sign_in import (
    GoogleIdentity,
    GoogleSignInAttempt,
    PasswordRequiredError,
    fetch_google_identity,
    link_google_account,
    seal,
    sign_in_with_google,
    start_google_sign_in,
    unseal,
)
from stoa_keep.core.login_attempts import (
    TooManyLoginAttemptsError,
    forget_login_attempts,
    register_login_attempt,
)
from stoa_keep.core.site_settings import is_signup_allowed
from stoa_keep.core.users import AccountLockedError, UserError, authenticate
from stoa_keep.web.account_emails import send_welcome_email
from stoa_keep.web.auth import DEVICE_COOKIE_NAME, client_key, login_page, start_session
from stoa_keep.web.templating import templates

router = APIRouter(prefix="/login/google", tags=["auth"])

ATTEMPT_COOKIE_NAME = "stoa_google_attempt"
LINK_COOKIE_NAME = "stoa_google_link"


class PendingGoogleLink(BaseModel):
    """Danh tính Google đang chờ mật khẩu Stoa Keep để nối."""

    identity: GoogleIdentity
    next_path: str


def _require_google_configured() -> None:
    if not get_settings().allows_google_sign_in:
        raise HTTPException(status_code=404)


def _set_sealed_cookie(response: Response, name: str, content: BaseModel) -> None:
    response.set_cookie(
        name,
        seal(content),
        max_age=600,
        path="/login/google",
        httponly=True,
        secure=not get_settings().is_local,
        # Quay lại từ trang Google là chuyển trang từ nơi khác tới, "strict" thì cookie không đi kèm
        samesite="lax",
    )


@router.get("")
def start(request: Request, user: OptionalUser, next: str | None = None) -> RedirectResponse:
    """Đưa người dùng sang trang đăng nhập của Google."""
    _require_google_configured()
    next_path = safe_next_path(next)
    if user is not None:
        return RedirectResponse(next_path, status_code=303)
    google_url, attempt = start_google_sign_in(
        str(request.url_for("finish_google_sign_in")), next_path
    )
    response = RedirectResponse(google_url, status_code=303)
    _set_sealed_cookie(response, ATTEMPT_COOKIE_NAME, attempt)
    return response


@router.get("/callback", name="finish_google_sign_in")
def finish(
    request: Request,
    session: DatabaseSession,
    background_tasks: BackgroundTasks,
    state: str = "",
    code: str = "",
) -> Response:
    """Google đưa người dùng về đây. Bấm Hủy bên đó thì không có `code`, về lại trang đăng nhập."""
    _require_google_configured()
    attempt = unseal(GoogleSignInAttempt, request.cookies.get(ATTEMPT_COOKIE_NAME))
    if attempt is None or not hmac.compare_digest(attempt.state.encode(), state.encode()):
        errors = {"form": "Lần đăng nhập bằng Google này đã hết hạn. Hãy bấm lại nút Google."}
        return login_page(request, session, "/", errors, status=400)
    if not code:
        response: Response = RedirectResponse("/login", status_code=303)
    else:
        response = _sign_in(request, session, background_tasks, attempt, code)
    response.delete_cookie(ATTEMPT_COOKIE_NAME, path="/login/google")
    return response


def _sign_in(
    request: Request,
    session: DatabaseSession,
    background_tasks: BackgroundTasks,
    attempt: GoogleSignInAttempt,
    code: str,
) -> Response:
    try:
        identity = fetch_google_identity(
            code, attempt, str(request.url_for("finish_google_sign_in"))
        )
        user, is_new = sign_in_with_google(session, identity, is_signup_allowed(session))
    except PasswordRequiredError:
        response = RedirectResponse("/login/google/link", status_code=303)
        pending = PendingGoogleLink(identity=identity, next_path=attempt.next_path)
        _set_sealed_cookie(response, LINK_COOKIE_NAME, pending)
        return response
    except UserError as error:
        return login_page(request, session, attempt.next_path, {"form": f"{error}."}, status=400)
    if is_new and get_settings().sends_email:
        background_tasks.add_task(send_welcome_email, user.email, str(request.base_url))
    return start_session(session, user, attempt.next_path)


def _link_page(
    request: Request, email: str, errors: dict[str, str] | None = None, status: int = 200
) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "google_link.html", {"email": email, "errors": errors or {}}, status_code=status
    )


@router.get("/link", response_class=HTMLResponse)
def link_form(request: Request) -> Response:
    """Email đã có tài khoản nhưng chưa xác minh: hỏi mật khẩu Stoa Keep một lần rồi mới nối."""
    _require_google_configured()
    pending = unseal(PendingGoogleLink, request.cookies.get(LINK_COOKIE_NAME))
    if pending is None:
        return RedirectResponse("/login", status_code=303)
    return _link_page(request, pending.identity.email)


@router.post("/link")
def link(
    request: Request, session: DatabaseSession, password: Annotated[str, Form()] = ""
) -> Response:
    """Đúng mật khẩu thì nối và đăng nhập. Số lần thử đếm chung với trang đăng nhập."""
    _require_google_configured()
    pending = unseal(PendingGoogleLink, request.cookies.get(LINK_COOKIE_NAME))
    if pending is None:
        return RedirectResponse("/login", status_code=303)
    email = pending.identity.email
    if not password:
        return _link_page(request, email, {"password": "Bạn chưa nhập mật khẩu."}, status=400)

    device_token = request.cookies.get(DEVICE_COOKIE_NAME)
    try:
        register_login_attempt(session, client_key(request), email, device_token)
        user = authenticate(session, email, password)
        if user is None:
            return _link_page(request, email, {"password": "Mật khẩu không đúng."}, status=400)
        forget_login_attempts(session, client_key(request), email, device_token)
        user = link_google_account(session, user, pending.identity)
    except TooManyLoginAttemptsError as error:
        return _link_page(request, email, {"form": f"{error}."}, status=429)
    except AccountLockedError as error:
        return _link_page(request, email, {"form": f"{error}."}, status=403)
    except UserError as error:
        return _link_page(request, email, {"form": f"{error}."}, status=400)
    response = start_session(session, user, pending.next_path)
    response.delete_cookie(LINK_COOKIE_NAME, path="/login/google")
    return response
