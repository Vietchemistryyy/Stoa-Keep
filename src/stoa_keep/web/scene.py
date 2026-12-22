"""Đưa chủ đề của cảnh nền vào mọi template."""

from fastapi import Request
from sqlmodel import Session

from stoa_keep.core.db import get_engine
from stoa_keep.core.scene_schedule import load_schedule
from stoa_keep.core.scene_themes import SCENE_THEMES, SceneTheme, today_in_vietnam

# Cookie chỉ đổi hình ảnh trên trình duyệt của người đặt nó, nên không cần ký hay kiểm tra quyền
SCENE_PREVIEW_COOKIE = "stoa_scene_preview"


def scene_context(request: Request) -> dict[str, SceneTheme | bool | None]:
    """Đang xem thử thì theo cookie xem thử, còn lại theo lịch chung của cả hệ thống."""
    preview = SCENE_THEMES.get(request.cookies.get(SCENE_PREVIEW_COOKIE, ""))
    if preview is not None:
        return {"scene_theme": preview, "is_scene_preview": True}
    with Session(get_engine()) as session:
        theme = load_schedule(session).theme_on(today_in_vietnam())
    return {"scene_theme": theme, "is_scene_preview": False}
