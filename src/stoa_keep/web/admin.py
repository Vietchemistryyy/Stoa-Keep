"""Trang quản trị: danh sách tài khoản, chỉ admin mở được (CORE-08).

Không hiển thị chi tiêu hay nhật ký: dữ liệu đó chỉ chủ tài khoản xem được (ADR-0007).
"""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from stoa_keep.core.auth import CurrentAdmin, DatabaseSession
from stoa_keep.core.clock import as_utc, to_local
from stoa_keep.core.users import list_users
from stoa_keep.web.templating import templates

router = APIRouter(tags=["admin"])


@router.get("/admin", response_class=HTMLResponse)
def account_list(request: Request, admin: CurrentAdmin, session: DatabaseSession) -> HTMLResponse:
    """Mọi tài khoản trong hệ thống; ngày tạo tính theo múi giờ của admin đang xem."""
    return templates.TemplateResponse(
        request,
        "admin.html",
        {
            "accounts": [
                (user, to_local(as_utc(user.created_at), admin.timezone))
                for user in list_users(session)
            ]
        },
    )
