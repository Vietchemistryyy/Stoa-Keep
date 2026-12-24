import pytest

from stoa_keep.core.administration import change_scene_theme
from stoa_keep.core.appearance import (
    Appearance,
    SceneThemeUnavailableError,
    appearance_of,
    save_appearance,
)
from stoa_keep.core.scene_themes import SCENE_THEMES
from stoa_keep.core.users import grant_admin


def test_new_account_is_light_and_follows_the_shared_schedule(make_user):
    assert appearance_of(make_user()) == Appearance("light", None, False, False)


def test_saved_appearance_belongs_to_one_account(db_session, make_user):
    viet, lan = make_user("viet@example.com"), make_user("lan@example.com")
    chosen = Appearance("dark", "autumn", True, True)
    save_appearance(db_session, viet, chosen)
    db_session.refresh(viet)
    db_session.refresh(lan)
    assert appearance_of(viet) == chosen
    assert appearance_of(lan) == Appearance("light", None, False, False)


def test_unknown_or_disabled_theme_is_refused_and_nothing_is_saved(db_session, make_user):
    user = make_user()
    admin = grant_admin(db_session, make_user("admin@example.com").email)
    change_scene_theme(db_session, admin, SCENE_THEMES["winter"], False)
    for theme_key in ("winter", "khong-co"):
        with pytest.raises(SceneThemeUnavailableError):
            save_appearance(db_session, user, Appearance("dark", theme_key, False, False))
    db_session.refresh(user)
    assert user.color_mode == "light"
