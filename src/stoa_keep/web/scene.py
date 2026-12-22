"""Đưa chủ đề của cảnh nền vào mọi template."""

from fastapi import Request

from stoa_keep.core.scene_themes import SceneTheme, theme_for, today_in_vietnam


def scene_context(request: Request) -> dict[str, SceneTheme | None]:
    return {"scene_theme": theme_for(today_in_vietnam())}
