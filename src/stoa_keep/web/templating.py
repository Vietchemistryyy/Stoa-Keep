from pathlib import Path

from fastapi.templating import Jinja2Templates

from stoa_keep.core.vietnamese_dates import format_date, format_time_and_date, format_weekday
from stoa_keep.web.scene import scene_context

WEB_DIR = Path(__file__).parent


def create_templates(*directories: Path) -> Jinja2Templates:
    """Tìm template ở `directories` trước, rồi tới template chung. Module cũng dùng hàm này để có
    cùng bộ lọc ngày giờ và cùng chủ đề cảnh nền."""
    templates = Jinja2Templates(
        directory=[*directories, WEB_DIR / "templates"], context_processors=[scene_context]
    )
    templates.env.filters["date"] = format_date
    templates.env.filters["weekday"] = format_weekday
    templates.env.filters["time_and_date"] = format_time_and_date
    return templates


templates = create_templates()
