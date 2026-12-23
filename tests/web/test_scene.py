import re
from datetime import date

import pytest

from stoa_keep.core.administration import change_scene_theme
from stoa_keep.core.scene_themes import SCENE_THEMES
from stoa_keep.core.users import grant_admin
from stoa_keep.web import scene


@pytest.mark.parametrize("key", SCENE_THEMES)
def test_every_theme_has_a_drawing_and_colors(client, key):
    client.cookies.set("stoa_scene_preview", key)
    page = client.get("/").text
    assert f'data-theme="{key}"' in page
    for part in ("theme-hanging", "theme-particle", "theme-particle-alt"):
        assert f'id="{part}"' in page
    assert f'[data-theme="{key}"] .app-page' in client.get("/static/scene-themes.css").text


@pytest.mark.parametrize("path", ["/login", "/", "/expenses", "/expenses/categories"])
def test_greeting_of_the_theme_is_carved_into_the_scene(logged_in_client, path):
    logged_in_client.cookies.set("stoa_scene_preview", "vu_lan")
    page = logged_in_client.get(path).text
    assert re.search(r'class="inscription"[^>]*>Công cha, nghĩa mẹ<', page)


def test_every_theme_moves_with_motions_that_exist(client):
    styles = client.get("/static/scene-themes.css").text
    for key in SCENE_THEMES:
        assert re.search(rf'\[data-theme="{key}"\] {{[^}}]*--particle-motion: ', styles), key
    used = set(re.findall(r"--(?:particle|alt)-motion: ([\w-]+)", styles))
    assert used <= set(re.findall(r"@keyframes ([\w-]+)", styles))


@pytest.mark.parametrize("key", SCENE_THEMES)
def test_drawing_stands_beside_the_expense_columns(logged_in_client, key):
    logged_in_client.cookies.set("stoa_scene_preview", key)
    page = logged_in_client.get("/expenses").text
    assert page.index('class="scene-drawing"') < page.index('id="month-colonnade"')
    assert 'class="scene-drawing"' not in logged_in_client.get("/").text


def test_pages_work_without_a_theme(client, db_session, make_user, monkeypatch):
    admin = grant_admin(db_session, make_user().email)
    change_scene_theme(db_session, admin, SCENE_THEMES["summer"], False)
    monkeypatch.setattr(scene, "today_in_vietnam", lambda: date(2026, 7, 10))
    response = client.get("/login")
    assert response.status_code == 200
    assert "data-theme" not in response.text


def test_opening_login_and_inner_pages_share_the_theme_of_the_day(logged_in_client, monkeypatch):
    monkeypatch.setattr(scene, "today_in_vietnam", lambda: date(2026, 12, 24))
    for path in ("/signup", "/", "/expenses", "/expenses/categories"):
        assert 'data-theme="christmas"' in logged_in_client.get(path).text


def test_unknown_preview_cookie_is_ignored(client, monkeypatch):
    monkeypatch.setattr(scene, "today_in_vietnam", lambda: date(2026, 12, 24))
    client.cookies.set("stoa_scene_preview", "../../etc/passwd")
    assert 'data-theme="christmas"' in client.get("/").text
