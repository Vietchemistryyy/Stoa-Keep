from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates
from sqlmodel import Session

from stoa_keep.core.auth import SESSION_COOKIE_NAME
from stoa_keep.core.db import get_engine
from stoa_keep.core.notifications import Notification, list_notifications
from stoa_keep.core.push import is_push_paused, push_paused_until, push_public_key
from stoa_keep.core.sessions import hash_token
from stoa_keep.core.users import User
from stoa_keep.core.vietnamese_dates import format_date, format_time_and_date, format_weekday
from stoa_keep.web.scene import scene_context

WEB_DIR = Path(__file__).parent


def csrf_context(request: Request) -> dict[str, str]:
    """Token cho ô `csrf_token` mà mọi form POST phải có (core/csrf.py)."""
    return {"csrf_token": request.state.csrf_token}


def notifications_for(user: User) -> list[Notification]:
    """Cho chuông ở đầu trang. Gọi trong template nên chỉ trang đầy đủ mới tốn truy vấn này, và số
    đếm được sau khi trang đã đánh dấu tin là đã đọc."""
    with Session(get_engine()) as session:
        return list_notifications(session, user)


def notifications_version(notifications: list[Notification]) -> str:
    """Trình duyệt gửi lại chuỗi này để hỏi "có gì khác không"."""
    return " ".join(f"{item.key}:{item.count}" for item in notifications)


def login_marker(request: Request) -> str:
    """Đổi sau mỗi lần đăng nhập, để trình duyệt biết phải đăng ký nhận thông báo lại."""
    return hash_token(request.cookies.get(SESSION_COOKIE_NAME, "")).hex()[:12]


def create_templates(*directories: Path) -> Jinja2Templates:
    """Tìm template ở `directories` trước, rồi tới template chung. Module cũng dùng hàm này để có
    cùng bộ lọc ngày giờ và cùng chủ đề cảnh nền và cùng token CSRF."""
    templates = Jinja2Templates(
        directory=[*directories, WEB_DIR / "templates"],
        context_processors=[scene_context, csrf_context],
    )
    templates.env.filters["date"] = format_date
    templates.env.filters["weekday"] = format_weekday
    templates.env.filters["time_and_date"] = format_time_and_date
    templates.env.globals["notifications_for"] = notifications_for
    templates.env.globals["notifications_version"] = notifications_version
    templates.env.globals["login_marker"] = login_marker
    templates.env.globals["notifications_are_paused"] = is_push_paused
    templates.env.globals["notifications_paused_until"] = push_paused_until
    templates.env.globals["push_public_key"] = push_public_key
    return templates


templates = create_templates()
