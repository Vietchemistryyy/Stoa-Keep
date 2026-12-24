"""Trang hồ sơ: tên và ảnh đại diện (CORE-11), giao diện tự chọn (CORE-16).

Logic nằm ở `core.profiles` và `core.appearance`.
"""

from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from stoa_keep.core.appearance import Appearance, SceneThemeUnavailableError, save_appearance
from stoa_keep.core.auth import AuthenticatedUser, CurrentUser, DatabaseSession
from stoa_keep.core.avatars import get_avatar
from stoa_keep.core.profiles import InvalidProfileError, save_profile
from stoa_keep.core.scene_schedule import load_schedule
from stoa_keep.core.scene_themes import EVENT_THEMES, SEASON_THEMES, today_in_vietnam
from stoa_keep.core.users import ColorMode, User
from stoa_keep.web.templating import templates

router = APIRouter(prefix="/profile", tags=["profile"])


def _profile_page(
    request: Request,
    session: DatabaseSession,
    user: User,
    errors: dict[str, str] | None = None,
    display_name: str | None = None,
) -> HTMLResponse:
    """Dựng trang hồ sơ; có lỗi thì giữ lại tên vừa gõ. Chủ đề admin đang tắt thì không cho chọn."""
    schedule = load_schedule(session)
    themes = [theme for theme in (*SEASON_THEMES, *EVENT_THEMES) if schedule.is_enabled(theme)]
    return templates.TemplateResponse(
        request,
        "profile.html",
        {
            "user": user,
            "errors": errors or {},
            "display_name": user.display_name if display_name is None else display_name,
            "themes": themes,
            "shared_theme": schedule.theme_on(today_in_vietnam()),
        },
        status_code=400 if errors else 200,
    )


@router.get("", response_class=HTMLResponse)
def profile(request: Request, user: CurrentUser, session: DatabaseSession) -> HTMLResponse:
    return _profile_page(request, session, user)


@router.post("")
def update_profile(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    display_name: Annotated[str, Form()] = "",
    avatar: UploadFile | None = None,
    remove_avatar: Annotated[bool, Form()] = False,
) -> Response:
    # Không chọn ảnh thì trình duyệt vẫn gửi một file không tên, không nội dung
    new_avatar = avatar.file.read() if avatar and avatar.filename else None
    try:
        save_profile(session, user, display_name, new_avatar, remove_avatar)
    except InvalidProfileError as error:
        errors = {field: f"{message}." for field, message in error.messages.items()}
        return _profile_page(request, session, user, errors, display_name)
    return RedirectResponse("/profile", status_code=303)


@router.post("/appearance")
def update_appearance(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    color_mode: Annotated[ColorMode, Form()],
    scene_theme: Annotated[str, Form()] = "",
    has_large_text: Annotated[bool, Form()] = False,
    has_still_scene: Annotated[bool, Form()] = False,
) -> Response:
    """`scene_theme` để trống là theo lịch chung."""
    appearance = Appearance(color_mode, scene_theme or None, has_large_text, has_still_scene)
    try:
        save_appearance(session, user, appearance)
    except SceneThemeUnavailableError as error:
        return _profile_page(request, session, user, {"appearance": f"{error}."})
    return RedirectResponse("/profile#appearance", status_code=303)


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
