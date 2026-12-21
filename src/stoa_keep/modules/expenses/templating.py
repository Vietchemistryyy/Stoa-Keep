"""Template của module: tìm ở thư mục riêng trước, rồi tới template chung (để dùng base.html)."""

from pathlib import Path

from fastapi.templating import Jinja2Templates

from stoa_keep.core.money import format_amount, format_money
from stoa_keep.web.templating import WEB_DIR

templates = Jinja2Templates(directory=[Path(__file__).parent / "templates", WEB_DIR / "templates"])
templates.env.filters["money"] = format_money
templates.env.filters["amount"] = format_amount
