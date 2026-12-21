"""Các trang HTML chung (trang chủ). Trang của từng tính năng nằm trong module tương ứng."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from stoa_keep.core.auth import CurrentUser
from stoa_keep.core.users import logical_today_for
from stoa_keep.web.templating import templates

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def home(request: Request, user: CurrentUser):
    return templates.TemplateResponse(request, "index.html", {"today": logical_today_for(user)})
