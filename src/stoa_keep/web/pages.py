"""Trang mở đầu và trang chủ. Trang của từng tính năng nằm trong module tương ứng."""

from datetime import timedelta

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, PlainTextResponse

from stoa_keep.core.auth import DatabaseSession, OptionalUser
from stoa_keep.core.clock import to_local, utc_now
from stoa_keep.core.config import get_settings
from stoa_keep.core.home_cards import build_home_cards
from stoa_keep.core.site_settings import is_signup_allowed
from stoa_keep.core.users import logical_today_for
from stoa_keep.web.quotes import OPENING_QUOTES, closing_quotes_for
from stoa_keep.web.templating import templates

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def home(request: Request, user: OptionalUser, session: DatabaseSession) -> HTMLResponse:
    """Khách thấy trang mở đầu; đã đăng nhập thì thấy trang chủ của mình."""
    if user is None:
        return templates.TemplateResponse(
            request,
            "landing.html",
            {"allows_signup": is_signup_allowed(session), "quotes": OPENING_QUOTES},
        )
    now = utc_now()
    today = logical_today_for(user, now)
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "today": today,
            "cards": build_home_cards(session, user),
            "closing": closing_quotes_for(to_local(now, user.timezone), today),
        },
    )


@router.get("/privacy", response_class=HTMLResponse)
def privacy(request: Request) -> HTMLResponse:
    """Mở cho mọi người: Google đòi địa chỉ này để cho người ngoài đăng nhập (ADR-0033)."""
    return templates.TemplateResponse(
        request,
        "privacy.html",
        # Chưa đặt khóa thì tin được lưu nguyên (ADR-0031), nên trang không được nói là đã mã hóa
        {"encrypts_messages": get_settings().message_encryption_key is not None},
    )


@router.get("/terms", response_class=HTMLResponse)
def terms(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "terms.html")


@router.get("/.well-known/security.txt", response_class=PlainTextResponse)
def security_contact() -> str:
    """Nơi báo lỗ hổng, theo RFC 9116. Cùng địa chỉ với `SECURITY.md`.

    RFC bắt buộc có ngày hết hạn; tính từ lúc mở để file không âm thầm quá hạn.
    """
    return (
        "Contact: https://github.com/Vietchemistryyy/Stoa-Keep/security/advisories/new\n"
        f"Expires: {utc_now() + timedelta(days=90):%Y-%m-%dT%H:%M:%SZ}\n"
        "Preferred-Languages: vi, en\n"
    )
