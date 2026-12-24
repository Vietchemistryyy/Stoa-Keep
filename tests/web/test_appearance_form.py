import re
from datetime import date

import pytest

from stoa_keep.core.administration import change_scene_theme, show_scene_theme
from stoa_keep.core.scene_themes import SCENE_THEMES
from stoa_keep.core.users import grant_admin
from stoa_keep.web import scene


@pytest.fixture(autouse=True)
def christmas_eve(monkeypatch):
    monkeypatch.setattr(scene, "today_in_vietnam", lambda: date(2026, 12, 24))


@pytest.fixture
def admin(db_session, make_user):
    return grant_admin(db_session, make_user("admin@example.com").email)


def choose(client, **choices):
    return client.post(
        "/profile/appearance", data={"color_mode": "light"} | choices, follow_redirects=False
    )


@pytest.mark.parametrize(
    ("color_mode", "media"),
    [("light", "not all"), ("dark", "all"), ("system", "(prefers-color-scheme: dark)")],
)
def test_color_mode_decides_when_dark_styles_apply(logged_in_client, color_mode, media):
    assert choose(logged_in_client, color_mode=color_mode).status_code == 303
    page = logged_in_client.get("/expenses").text
    assert re.search(r'id="dark-styles"[^>]*media="([^"]*)"', page)[1] == media


def test_visitors_never_get_dark_styles(client):
    assert "dark-styles" not in client.get("/").text


def test_large_text_and_still_scene_apply_to_every_page(logged_in_client):
    assert '<html lang="vi" data-theme="christmas">' in logged_in_client.get("/").text
    choose(logged_in_client, has_large_text="true", has_still_scene="true")
    for path in ("/", "/profile"):
        opening_tag = re.search("<html[^>]*>", logged_in_client.get(path).text)[0]
        assert 'data-motion="still"' in opening_tag
        assert "data-large-text" in opening_tag


def test_own_theme_wins_over_the_theme_admin_shows_to_everyone(logged_in_client, db_session, admin):
    show_scene_theme(db_session, admin, SCENE_THEMES["halloween"], None)
    assert 'data-theme="halloween"' in logged_in_client.get("/").text
    choose(logged_in_client, scene_theme="spring")
    assert 'data-theme="spring"' in logged_in_client.get("/").text
    choose(logged_in_client, scene_theme="")
    assert 'data-theme="halloween"' in logged_in_client.get("/").text


def test_theme_turned_off_by_admin_falls_back_and_cannot_be_chosen(
    logged_in_client, db_session, admin
):
    choose(logged_in_client, scene_theme="spring")
    change_scene_theme(db_session, admin, SCENE_THEMES["spring"], False)
    page = logged_in_client.get("/profile").text
    assert '<html lang="vi" data-theme="christmas">' in page
    assert 'name="scene_theme" value="spring"' not in page
    assert 'name="scene_theme" value="" checked' in page
    response = choose(logged_in_client, scene_theme="spring")
    assert response.status_code == 400
    assert "Chủ đề này không còn dùng được" in response.text


def test_preview_wins_over_own_theme(logged_in_client):
    choose(logged_in_client, scene_theme="spring")
    logged_in_client.cookies.set("stoa_scene_preview", "vu_lan")
    page = logged_in_client.get("/profile").text
    assert '<html lang="vi" data-theme="vu_lan">' in page
    assert "Bạn đang xem thử một chủ đề" in page
