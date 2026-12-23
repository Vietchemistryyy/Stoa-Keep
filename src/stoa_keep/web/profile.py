"""Trang hồ sơ: tên hiển thị và ảnh đại diện (CORE-11). Logic nằm ở `core.users`, `core.avatars`."""

from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from stoa_keep.core.auth import AuthenticatedUser, CurrentUser, DatabaseSession
from stoa_keep.core.avatars import InvalidAvatarError, get_avatar, remove_avatar, set_avatar
from stoa_keep.core.users import InvalidDisplayNameError, User, change_display_name
from stoa_keep.web.templating import templates

router = APIRouter(prefix="/profile", tags=["profile"])


def _profile_page(
    request: Request,
    user: User,
    errors: dict[str, str] | None = None,
    display_name: str | None = None,
) -> HTMLResponse:
    """Dựng trang hồ sơ; có lỗi thì giữ lại tên vừa gõ."""
    return templates.TemplateResponse(
        request,
        "profile.html",
        {
            "user": user,
            "errors": errors or {},
            "display_name": user.display_name if display_name is None else display_name,
        },
        status_code=400 if errors else 200,
    )


@router.get("", response_class=HTMLResponse)
def profile(request: Request, user: CurrentUser) -> HTMLResponse:
    return _profile_page(request, user)


@router.post("")
def update_profile(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    display_name: Annotated[str, Form()] = "",
) -> Response:
    try:
        change_display_name(session, user, display_name)
    except InvalidDisplayNameError as error:
        return _profile_page(request, user, {"display_name": f"{error}."}, display_name)
    return RedirectResponse("/profile", status_code=303)


@router.post("/avatar")
def update_avatar(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    avatar: UploadFile | None = None,
) -> Response:
    try:
        set_avatar(session, user, avatar.file.read() if avatar else b"")
    except InvalidAvatarError as error:
        return _profile_page(request, user, {"avatar": f"{error}."})
    return RedirectResponse("/profile", status_code=303)


@router.post("/avatar/delete")
def delete_avatar(user: CurrentUser, session: DatabaseSession) -> RedirectResponse:
    remove_avatar(session, user)
    return RedirectResponse("/profile", status_code=303)


@router.get("/avatar/{version}")
def avatar_image(version: str, user: AuthenticatedUser, session: DatabaseSession) -> Response:
    """Ảnh của chính người đang đăng nhập; không có đường dẫn nào tới ảnh của người khác.

    Đổi ảnh là đổi địa chỉ, nên trình duyệt nhớ ảnh lâu được mà không bao giờ hiện nhầm ảnh cũ.
    """
    image = get_avatar(session, user, version)
    if image is None:
        raise HTTPException(status_code=404)
    return Response(
        image,
        media_type="image/webp",
        headers={"Cache-Control": "private, max-age=31536000, immutable"},
    )
