"""Trang mở đầu và trang chủ. Trang của từng tính năng nằm trong module tương ứng."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from stoa_keep.core.auth import DatabaseSession, OptionalUser
from stoa_keep.core.home_cards import build_home_cards
from stoa_keep.core.site_settings import is_signup_allowed
from stoa_keep.core.users import logical_today_for
from stoa_keep.web.quotes import CLOSING_QUOTES, OPENING_QUOTES
from stoa_keep.web.templating import templates

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def home(
    request: Request, user: OptionalUser, session: DatabaseSession, quote: int = 0
) -> HTMLResponse:
    """Khách thấy trang mở đầu; đã đăng nhập thì thấy trang chủ của mình."""
    if user is None:
        return templates.TemplateResponse(
            request,
            "landing.html",
            {"allows_signup": is_signup_allowed(session), "quotes": OPENING_QUOTES},
        )
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "today": logical_today_for(user),
            "cards": build_home_cards(session, user),
            "quotes": CLOSING_QUOTES,
            "quote_number": quote % len(CLOSING_QUOTES),
            "next_quote_number": (quote + 1) % len(CLOSING_QUOTES),
        },
    )
