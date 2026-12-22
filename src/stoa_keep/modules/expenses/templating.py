"""Template của module: tìm ở thư mục riêng trước, rồi tới template chung (để dùng base.html)."""

from pathlib import Path

from stoa_keep.core.money import format_amount, format_money
from stoa_keep.web.templating import create_templates

templates = create_templates(Path(__file__).parent / "templates")
templates.env.filters["money"] = format_money
templates.env.filters["amount"] = format_amount
