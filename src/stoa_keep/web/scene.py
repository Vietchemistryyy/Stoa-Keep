"""Đưa chủ đề của cảnh nền vào mọi template."""

from fastapi import Request
from sqlmodel import Session

from stoa_keep.core.appearance import Appearance
from stoa_keep.core.db import get_engine
from stoa_keep.core.scene_schedule import load_schedule
from stoa_keep.core.scene_themes import SCENE_THEMES, SceneTheme, today_in_vietnam

# Cookie chỉ đổi hình ảnh trên trình duyệt của người đặt nó, nên không cần ký hay kiểm tra quyền
SCENE_PREVIEW_COOKIE = "stoa_scene_preview"


def scene_context(request: Request) -> dict[str, SceneTheme | Appearance | bool | str | None]:
    """Chủ đề đang xem thử được ưu tiên, rồi tới chủ đề người dùng tự chọn, rồi tới lịch chung."""
    appearance: Appearance | None = getattr(request.state, "appearance", None)
    preview = SCENE_THEMES.get(request.cookies.get(SCENE_PREVIEW_COOKIE, ""))
    if preview is not None:
        return {
            "scene_theme": preview,
            "is_scene_preview": True,
            "appearance": appearance,
            "inscription": preview.greeting,
        }
    with Session(get_engine()) as session:
        schedule = load_schedule(session)
    own_theme = SCENE_THEMES.get(appearance.scene_theme_key or "") if appearance else None
    if own_theme is None or not schedule.is_enabled(own_theme):
        own_theme = None
    theme = own_theme or schedule.theme_on(today_in_vietnam())
    greeting = theme.greeting if theme else None
    return {
        "scene_theme": theme,
        "is_scene_preview": False,
        "appearance": appearance,
        "inscription": getattr(request.state, "own_inscription", None) or greeting,
    }
