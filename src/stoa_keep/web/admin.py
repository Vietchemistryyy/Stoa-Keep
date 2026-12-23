"""Trang quản trị: tài khoản, đăng ký, thống kê và nhật ký thao tác, chỉ admin mở được (CORE-08).

Không hiển thị chi tiêu hay nhật ký cá nhân: dữ liệu đó chỉ chủ tài khoản xem được (ADR-0007).
"""

from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from stoa_keep.core import administration
from stoa_keep.core.auth import CurrentAdmin, DatabaseSession
from stoa_keep.core.clock import as_utc, to_local
from stoa_keep.core.login_throttle import password_check_throttle
from stoa_keep.core.passwords import verify_password
from stoa_keep.core.scene_schedule import load_schedule
from stoa_keep.core.scene_themes import today_in_vietnam
from stoa_keep.core.site_settings import is_signup_allowed
from stoa_keep.core.users import User, UserNotFoundError, get_user, list_users
from stoa_keep.web.templating import templates

router = APIRouter(prefix="/admin", tags=["admin"])


class AccountOperation(StrEnum):
    """Phần cuối đường dẫn của mỗi thao tác lên một tài khoản."""

    RESET = "reset-password"
    LOCK = "lock"
    UNLOCK = "unlock"
    DELETE = "delete"


@router.get("", response_class=HTMLResponse)
def dashboard(request: Request, admin: CurrentAdmin, session: DatabaseSession) -> HTMLResponse:
    """Thống kê, công tắc đăng ký, danh sách tài khoản và các thao tác gần đây."""
    return templates.TemplateResponse(
        request,
        "admin.html",
        {
            "admin": admin,
            "statistics": administration.get_account_statistics(session),
            "allows_signup": is_signup_allowed(session),
            "accounts": list_users(session),
            "scene_schedule": load_schedule(session),
            "today": today_in_vietnam(),
            "actions": administration.list_recent_actions(session),
            # Mọi thời điểm trên trang hiện theo múi giờ của admin đang xem
            "local_time": lambda moment: to_local(as_utc(moment), admin.timezone),
        },
    )


@router.post("/signup")
def update_signup(
    admin: CurrentAdmin, session: DatabaseSession, allowed: Annotated[bool, Form()]
) -> RedirectResponse:
    administration.set_signup_allowed(session, admin, allowed)
    return RedirectResponse("/admin", status_code=303)


def _find_other_account(session: DatabaseSession, admin: User, user_id: int) -> User:
    account = get_user(session, user_id)
    if account is None or account.id == admin.id:
        raise HTTPException(status_code=404)
    return account


def _confirmation_page(
    request: Request,
    account: User,
    operation: AccountOperation,
    error: str | None = None,
    status: int = 200,
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "admin_confirm.html",
        {"account": account, "operation": operation.value, "error": error},
        status_code=status,
    )


@router.get("/accounts/{user_id}/{operation}", response_class=HTMLResponse)
def confirm_operation(
    request: Request,
    user_id: int,
    operation: AccountOperation,
    admin: CurrentAdmin,
    session: DatabaseSession,
) -> HTMLResponse:
    """Trang nói rõ hậu quả và hỏi lại mật khẩu của admin trước khi làm."""
    return _confirmation_page(request, _find_other_account(session, admin, user_id), operation)


def _password_problem(admin: User, password: str) -> tuple[str, int] | None:
    """Kiểm tra lại mật khẩu của admin; trả về thông báo và mã HTTP nếu chưa được làm tiếp."""
    throttle_key = str(admin.id)
    if password_check_throttle.is_locked(throttle_key):
        return "Bạn đã nhập sai mật khẩu quá nhiều lần. Hãy thử lại sau 15 phút.", 429
    if not password:
        return "Bạn chưa nhập mật khẩu của mình.", 400
    if not verify_password(admin.password_hash, password):
        password_check_throttle.record_failure(throttle_key)
        return "Mật khẩu của bạn không đúng.", 400
    password_check_throttle.reset(throttle_key)
    return None


@router.post("/accounts/{user_id}/{operation}")
def run_operation(
    request: Request,
    user_id: int,
    operation: AccountOperation,
    admin: CurrentAdmin,
    session: DatabaseSession,
    admin_password: Annotated[str, Form()] = "",
) -> Response:
    account = _find_other_account(session, admin, user_id)
    problem = _password_problem(admin, admin_password)
    if problem is not None:
        message, status = problem
        return _confirmation_page(request, account, operation, message, status)
    try:
        match operation:
            case AccountOperation.RESET:
                temporary_password = administration.reset_password(session, admin, user_id)
                return templates.TemplateResponse(
                    request,
                    "admin_temporary_password.html",
                    {"account": account, "temporary_password": temporary_password},
                    headers={"Cache-Control": "no-store"},
                )
            case AccountOperation.LOCK:
                administration.lock_account(session, admin, user_id)
            case AccountOperation.UNLOCK:
                administration.unlock_account(session, admin, user_id)
            case AccountOperation.DELETE:
                administration.delete_account(session, admin, user_id)
    except (administration.AdminRequiredError, UserNotFoundError) as error:
        # Người khác vừa xóa tài khoản này, hoặc vừa khóa chính admin đang thao tác
        raise HTTPException(status_code=404) from error
    return RedirectResponse("/admin", status_code=303)
