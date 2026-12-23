"""Khung của trang tổng kết cuối ngày. Nội dung từng mục do module tương ứng trả (ADR-0009)."""

from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from stoa_keep.core.auth import CurrentUser
from stoa_keep.core.daily_review import sections
from stoa_keep.core.users import has_day_started, logical_today_for
from stoa_keep.web.templating import templates

router = APIRouter(prefix="/review", tags=["review"])


@router.get("", response_class=HTMLResponse)
def today_review_page(request: Request, user: CurrentUser) -> HTMLResponse:
    return review_page(request, logical_today_for(user), user)


@router.get("/{day}", response_class=HTMLResponse)
def review_page(request: Request, day: date, user: CurrentUser) -> HTMLResponse:
    if not has_day_started(user, day):
        raise HTTPException(status_code=404, detail="Chỉ xem được hôm nay và những ngày đã qua.")
    today = logical_today_for(user)
    shown_sections = [item for item in sections() if day == today or not item.is_today_only]
    return templates.TemplateResponse(
        request,
        "review.html",
        {
            "day": day,
            "today": today,
            "previous_day": day - timedelta(days=1),
            "next_day": day + timedelta(days=1),
            "sections": shown_sections,
            # Hai mục dùng chung một file thì chỉ nạp một lần
            "scripts": dict.fromkeys(name for item in shown_sections for name in item.scripts),
        },
    )
