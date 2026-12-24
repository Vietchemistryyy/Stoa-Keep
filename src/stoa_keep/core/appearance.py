"""Giao diện mỗi người tự chọn trong trang hồ sơ (CORE-16, ADR-0025)."""

from dataclasses import dataclass

from sqlmodel import Session

from stoa_keep.core.scene_schedule import load_schedule
from stoa_keep.core.scene_themes import SCENE_THEMES
from stoa_keep.core.users import ColorMode, User, UserError


class SceneThemeUnavailableError(UserError):
    pass


@dataclass(frozen=True)
class Appearance:
    """`scene_theme_key` là None thì cảnh nền theo lịch chung của admin."""

    color_mode: ColorMode
    scene_theme_key: str | None
    has_large_text: bool
    has_still_scene: bool


def appearance_of(user: User) -> Appearance:
    return Appearance(
        user.color_mode, user.scene_theme_key, user.has_large_text, user.has_still_scene
    )


def save_appearance(session: Session, user: User, appearance: Appearance) -> None:
    """Chủ đề không có hoặc đang bị admin tắt thì không lưu gì."""
    if appearance.scene_theme_key is not None:
        theme = SCENE_THEMES.get(appearance.scene_theme_key)
        if theme is None or not load_schedule(session).is_enabled(theme):
            raise SceneThemeUnavailableError("Chủ đề này không còn dùng được. Hãy chọn chủ đề khác")
    user.color_mode = appearance.color_mode
    user.scene_theme_key = appearance.scene_theme_key
    user.has_large_text = appearance.has_large_text
    user.has_still_scene = appearance.has_still_scene
    session.add(user)
    session.commit()
