"""Trang hồ sơ: tên và ảnh đại diện (CORE-11), giao diện tự chọn (CORE-16), góc riêng (CORE-17),
tài khoản nhận tiền (ADR-0049).

Logic nằm ở `core.profiles`, `core.appearance`, `core.own_corner` và `core.bank_accounts`.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from stoa_keep.core.appearance import Appearance, SceneThemeUnavailableError, save_appearance
from stoa_keep.core.auth import AuthenticatedUser, CurrentUser, DatabaseSession
from stoa_keep.core.avatars import get_avatar
from stoa_keep.core.bank_accounts import (
    BankAccountInput,
    InvalidBankAccountError,
    delete_bank_account,
    get_bank_account,
    get_bank_account_input,
    make_account_qr,
    save_bank_account,
)
from stoa_keep.core.banks import BANKS
from stoa_keep.core.config import get_settings
from stoa_keep.core.journey import build_journey
from stoa_keep.core.own_corner import (
    InvalidDayStartHourError,
    InvalidInscriptionError,
    save_own_corner,
)
from stoa_keep.core.profiles import InvalidProfileError, save_profile
from stoa_keep.core.scene_schedule import load_schedule
from stoa_keep.core.scene_themes import EVENT_THEMES, SEASON_THEMES, today_in_vietnam
from stoa_keep.core.users import ColorMode, User
from stoa_keep.web.templating import templates


@dataclass(frozen=True)
class CornerInput:
    """Những gì đang có trong form góc riêng, để có lỗi thì người dùng không phải gõ lại."""

    inscription: str | None
    day_start_hour: int


router = APIRouter(prefix="/profile", tags=["profile"])


def _profile_page(
    request: Request,
    session: DatabaseSession,
    user: User,
    errors: dict[str, str] | None = None,
    display_name: str | None = None,
    corner: CornerInput | None = None,
    typed_account: BankAccountInput | None = None,
) -> HTMLResponse:
    """Có lỗi thì giữ lại những gì vừa gõ. Chủ đề admin đang tắt thì không cho chọn."""
    schedule = load_schedule(session)
    themes = [theme for theme in (*SEASON_THEMES, *EVENT_THEMES) if schedule.is_enabled(theme)]
    bank_account = typed_account or get_bank_account_input(session, user.id)
    corner = corner or CornerInput(user.own_inscription, user.day_start_hour)
    return templates.TemplateResponse(
        request,
        "profile.html",
        {
            "bank_account": bank_account,
            "account_qr": make_account_qr(bank_account),
            "has_bank_account": get_bank_account(session, user.id) is not None,
            "banks": BANKS.values(),
            "corner": corner,
            "day_start_hours": sorted({*range(9), corner.day_start_hour}),
            "journey": build_journey(session, user),
            "user": user,
            "can_verify_email": get_settings().sends_email and user.email_verified_at is None,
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


@router.post("/corner")
def update_own_corner(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    day_start_hour: Annotated[int, Form()],
    inscription: Annotated[str, Form()] = "",
) -> Response:
    try:
        save_own_corner(session, user, inscription, day_start_hour)
    except InvalidInscriptionError as error:
        errors = {"inscription": f"{error}."}
    except InvalidDayStartHourError as error:
        errors = {"day_start_hour": f"{error}."}
    else:
        return RedirectResponse("/profile#own-corner", status_code=303)
    corner = CornerInput(inscription, day_start_hour)
    return _profile_page(request, session, user, errors, corner=corner)


@router.post("/bank-account")
def update_bank_account(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    bank_code: Annotated[str, Form()] = "",
    account_number: Annotated[str, Form()] = "",
    holder_name: Annotated[str, Form()] = "",
) -> Response:
    try:
        save_bank_account(session, user, bank_code, account_number, holder_name)
    except InvalidBankAccountError as error:
        errors = {field: f"{message}." for field, message in error.messages.items()}
        typed_account = BankAccountInput(bank_code, account_number, holder_name)
        return _profile_page(request, session, user, errors, typed_account=typed_account)
    return RedirectResponse("/profile#bank-account", status_code=303)


@router.post("/partials/account-qr", response_class=HTMLResponse)
def account_qr(
    request: Request,
    _user: CurrentUser,
    bank_code: Annotated[str, Form()] = "",
    account_number: Annotated[str, Form()] = "",
) -> HTMLResponse:
    """Mã QR của tài khoản đang gõ, không lưu gì. Là POST để số tài khoản không vào nhật ký."""
    typed = BankAccountInput(bank_code, account_number)
    return templates.TemplateResponse(
        request, "_account_qr.html", {"account_qr": make_account_qr(typed)}
    )


@router.post("/bank-account/delete")
def remove_bank_account(user: CurrentUser, session: DatabaseSession) -> RedirectResponse:
    delete_bank_account(session, user)
    return RedirectResponse("/profile#bank-account", status_code=303)


@router.post("/activity-status")
def update_activity_status_choice(
    user: CurrentUser,
    session: DatabaseSession,
    shows_activity_status: Annotated[bool, Form()] = False,
) -> RedirectResponse:
    user.shows_activity_status = shows_activity_status
    session.add(user)
    session.commit()
    return RedirectResponse("/profile#activity-status", status_code=303)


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
