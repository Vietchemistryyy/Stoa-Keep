"""Trang mở đầu và trang chủ. Trang của từng tính năng nằm trong module tương ứng."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from stoa_keep.core.auth import CurrentUser, DatabaseSession, OptionalUser
from stoa_keep.core.home_cards import build_home_cards
from stoa_keep.core.site_settings import is_signup_allowed
from stoa_keep.core.users import logical_today_for
from stoa_keep.web.quotes import CLOSING_QUOTES, OPENING_QUOTES, Quote
from stoa_keep.web.templating import templates

router = APIRouter()


def _closing_quote(number: int) -> dict[str, Quote | int]:
    """Biến cho `_closing_quote.html`; hết danh sách thì quay lại câu đầu."""
    number %= len(CLOSING_QUOTES)
    return {
        "quote": CLOSING_QUOTES[number],
        "quote_number": number,
        "next_quote_number": (number + 1) % len(CLOSING_QUOTES),
        "quote_count": len(CLOSING_QUOTES),
    }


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
            **_closing_quote(quote),
        },
    )


@router.get("/partials/closing-quote", response_class=HTMLResponse)
def closing_quote(request: Request, user: CurrentUser, quote: int = 0) -> HTMLResponse:
    """Câu kế tiếp ở cuối trang chủ, HTMX thay vào tại chỗ."""
    return templates.TemplateResponse(request, "_closing_quote.html", _closing_quote(quote))
