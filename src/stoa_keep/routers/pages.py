"""Các trang HTML hiển thị cho người dùng."""

from datetime import date

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from stoa_keep.templating import templates

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request, "index.html", {"today": date.today()})
