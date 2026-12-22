from datetime import date

import pytest

from stoa_keep.core.scene_themes import SCENE_THEMES
from stoa_keep.web import scene


@pytest.mark.parametrize("key", SCENE_THEMES)
def test_every_theme_has_a_drawing_and_colors(client, monkeypatch, key):
    monkeypatch.setattr(scene, "theme_for", lambda day: SCENE_THEMES[key])
    page = client.get("/").text
    assert f'data-theme="{key}"' in page
    for part in ("theme-ground", "theme-particle", "theme-particle-alt"):
        assert f'id="{part}"' in page
    assert f'[data-theme="{key}"] .app-page' in client.get("/static/scene-themes.css").text


def test_pages_work_without_a_theme(client, monkeypatch):
    monkeypatch.setattr(scene, "theme_for", lambda day: None)
    response = client.get("/login")
    assert response.status_code == 200
    assert "data-theme" not in response.text


def test_opening_login_and_inner_pages_share_the_theme_of_the_day(
    client, logged_in_client, monkeypatch
):
    monkeypatch.setattr(scene, "today_in_vietnam", lambda: date(2026, 12, 24))
    for path in ("/signup", "/", "/expenses", "/expenses/categories"):
        assert 'data-theme="christmas"' in logged_in_client.get(path).text
