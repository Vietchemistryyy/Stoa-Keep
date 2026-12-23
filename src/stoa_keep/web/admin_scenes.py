"""Trang quản trị chủ đề của cảnh nền (CORE-10, ADR-0011). Chỉ admin mở được."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import BaseModel, Field, ValidationError

from stoa_keep.core import administration
from stoa_keep.core.auth import CurrentAdmin, DatabaseSession, OptionalUser
from stoa_keep.core.config import get_settings
from stoa_keep.core.scene_schedule import load_schedule
from stoa_keep.core.scene_themes import (
    EVENT_THEMES,
    SCENE_THEMES,
    SEASON_THEMES,
    EventTheme,
    SceneTheme,
    today_in_vietnam,
)
from stoa_keep.core.vietnamese_dates import parse_date
from stoa_keep.web.scene import SCENE_PREVIEW_COOKIE
from stoa_keep.web.templating import templates

router = APIRouter(tags=["admin"])


class DaysInput(BaseModel):
    before: int = Field(ge=0, le=60)
    after: int = Field(ge=0, le=60)


def _scenes_page(
    request: Request,
    session: DatabaseSession,
    year: int | None = None,
    errors: dict[str, str] | None = None,
) -> HTMLResponse:
    """`errors`: thông báo theo key của chủ đề, hoặc "choice" cho form chọn chủ đề chung."""
    today = today_in_vietnam()
    year = year or today.year
    schedule = load_schedule(session)
    return templates.TemplateResponse(
        request,
        "admin_scenes.html",
        {
            "today": today,
            "year": year,
            "schedule": schedule,
            "periods": sorted(
                (schedule.period(theme, year) for theme in EVENT_THEMES),
                key=lambda period: period.main_day,
            ),
            "seasons": SEASON_THEMES,
            "events": EVENT_THEMES,
            "next_event": schedule.next_event(today),
            "errors": errors or {},
        },
        status_code=400 if errors else 200,
    )


def _find_theme(theme_key: str) -> SceneTheme:
    theme = SCENE_THEMES.get(theme_key)
    if theme is None:
        raise HTTPException(status_code=404)
    return theme


@router.get("/admin/scenes", response_class=HTMLResponse)
def scenes_page(
    request: Request, admin: CurrentAdmin, session: DatabaseSession, year: int | None = None
) -> HTMLResponse:
    # Công thức âm lịch chỉ dùng cho khoảng này
    if year is not None and not 1901 <= year <= 2099:
        raise HTTPException(status_code=404)
    return _scenes_page(request, session, year)


@router.post("/admin/scenes/themes/{theme_key}")
def change_theme(
    request: Request,
    theme_key: str,
    admin: CurrentAdmin,
    session: DatabaseSession,
    is_enabled: Annotated[bool, Form()] = False,
    days_before: Annotated[str, Form()] = "",
    days_after: Annotated[str, Form()] = "",
) -> Response:
    theme = _find_theme(theme_key)
    days: tuple[int, int] | tuple[()] = ()
    if isinstance(theme, EventTheme):
        try:
            parsed = DaysInput.model_validate({"before": days_before, "after": days_after})
        except ValidationError:
            message = "Số ngày là số nguyên từ 0 đến 60."
            return _scenes_page(request, session, errors={theme_key: message})
        days = (parsed.before, parsed.after)
    administration.change_scene_theme(session, admin, theme, is_enabled, *days)
    return RedirectResponse(f"/admin/scenes#theme-{theme_key}", status_code=303)


def _parse_end_day(text: str) -> date | None:
    """Để trống là không có hạn. Ném ValueError với câu giải thích nếu không dùng được."""
    if not text.strip():
        return None
    try:
        end_day = parse_date(text)
    except ValueError as error:
        raise ValueError("Ngày viết theo dạng ngày/tháng/năm, ví dụ 31/12/2026.") from error
    if end_day < today_in_vietnam():
        raise ValueError("Ngày này đã qua. Hãy chọn từ hôm nay trở đi.")
    return end_day


@router.post("/admin/scenes/show")
def show_theme(
    request: Request,
    admin: CurrentAdmin,
    session: DatabaseSession,
    theme_key: Annotated[str, Form()] = "",
    shown_until: Annotated[str, Form()] = "",
) -> Response:
    theme = _find_theme(theme_key)
    try:
        end_day = _parse_end_day(shown_until)
    except ValueError as error:
        return _scenes_page(request, session, errors={"choice": str(error)})
    administration.show_scene_theme(session, admin, theme, end_day)
    return RedirectResponse("/admin/scenes", status_code=303)


@router.post("/admin/scenes/follow-calendar")
def follow_calendar(admin: CurrentAdmin, session: DatabaseSession) -> RedirectResponse:
    administration.follow_scene_calendar(session, admin)
    return RedirectResponse("/admin/scenes", status_code=303)


@router.post("/admin/scenes/preview")
def start_preview(admin: CurrentAdmin, theme_key: Annotated[str, Form()] = "") -> RedirectResponse:
    """Chỉ đổi cảnh trên trình duyệt này, tới khi bấm "Thôi xem thử" hoặc đóng trình duyệt. Giữ cả
    sau khi đăng xuất, để xem được trang mở đầu và đăng nhập."""
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(
        SCENE_PREVIEW_COOKIE,
        _find_theme(theme_key).key,
        httponly=True,
        secure=get_settings().env != "development",
        samesite="lax",
    )
    return response


@router.post("/scene-preview/stop")
def stop_preview(user: OptionalUser) -> RedirectResponse:
    is_admin = user is not None and user.is_admin
    response = RedirectResponse("/admin/scenes" if is_admin else "/", status_code=303)
    response.delete_cookie(SCENE_PREVIEW_COOKIE)
    return response
