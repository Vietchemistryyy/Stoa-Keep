"""Template của module: tìm ở thư mục riêng trước, rồi tới template chung (để dùng base.html)."""

from pathlib import Path

from stoa_keep.core.money import format_amount, format_money, format_short_money
from stoa_keep.modules.expenses.category_icons import CATEGORY_ICONS
from stoa_keep.web.templating import create_templates

templates = create_templates(Path(__file__).parent / "templates")
templates.env.filters["money"] = format_money
templates.env.filters["amount"] = format_amount
templates.env.filters["short_money"] = format_short_money
templates.env.globals["category_icons"] = CATEGORY_ICONS
