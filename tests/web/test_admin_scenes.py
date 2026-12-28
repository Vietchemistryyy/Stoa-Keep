import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from stoa_keep.core.administration import list_recent_actions
from stoa_keep.core.scene_schedule import load_schedule
from stoa_keep.core.scene_themes import EVENT_THEMES
from stoa_keep.core.users import grant_admin
from stoa_keep.main import create_app
from stoa_keep.web import admin, admin_scenes, scene

ADMIN_POSTS = (
    "/admin/scenes/themes/halloween",
    "/admin/scenes/show",
    "/admin/scenes/follow-calendar",
    "/admin/scenes/preview",
)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    for module in (scene, admin, admin_scenes):
        monkeypatch.setattr(module, "today_in_vietnam", lambda: date(2026, 12, 22))


@pytest.fixture
def admin_client(logged_in_client, db_session):
    grant_admin(db_session, logged_in_client.user.email)
    return logged_in_client


def test_page_lists_the_year_in_date_order(admin_client):
    page = admin_client.get("/admin/scenes?year=2026").text
    keys = re.findall(r'<li id="theme-(\w+)"', page)
    assert len(keys) == len(EVENT_THEMES) + 4
    assert keys[:3] == ["new_year", "valentine", "lunar_new_year"]
    assert "17/02/2026" in page  # Tết
    assert "26/04/2026" in page  # Giỗ Tổ
    assert "Đang hiện Giáng sinh" in page
    assert "Tiếp theo là Tết Dương lịch, từ 27/12/2026" in page


def test_each_theme_box_shows_its_own_drawing_and_colors(admin_client):
    page = admin_client.get("/admin/scenes").text
    for key, box in re.findall(r'<li id="theme-(\w+)"(.*?)</li>', page, re.DOTALL):
        assert set(re.findall(r'data-theme="(\w+)"', box)) == {key}
        assert '<svg class="theme-picture' in box


def test_drawings_of_all_themes_do_not_repeat_ids(admin_client):
    ids = re.findall(r'\sid="([^"]+)"', admin_client.get("/admin/scenes").text)
    assert len(ids) == len(set(ids))


def test_admin_page_shows_the_picture_of_the_current_theme(admin_client):
    page = admin_client.get("/admin").text
    assert 'class="theme-picture theme-colors" data-theme="christmas"' in page


def test_year_outside_the_calendar_is_not_found(admin_client):
    assert admin_client.get("/admin/scenes?year=1800").status_code == 404


def test_normal_user_cannot_see_or_change_themes(logged_in_client, db_session):
    assert logged_in_client.get("/admin/scenes").status_code == 404
    form = {"theme_key": "halloween", "days_before": "1", "days_after": "1"}
    for path in ADMIN_POSTS:
        assert logged_in_client.post(path, data=form).status_code == 404
    schedule = load_schedule(db_session)
    assert (schedule.settings, schedule.choice) == ({}, None)


def test_admin_turns_theme_off_and_changes_days(admin_client, db_session):
    admin_client.post(
        "/admin/scenes/themes/christmas", data={"days_before": "3", "days_after": "0"}
    )
    setting = load_schedule(db_session).settings["christmas"]
    assert (setting.is_enabled, setting.days_before, setting.days_after) == (False, 3, 0)
    assert 'data-theme="winter"' in admin_client.get("/").text
    assert [item.action for item in list_recent_actions(db_session)] == ["change_scene_theme"]
    assert "Giáng sinh" in admin_client.get("/admin").text


@pytest.mark.parametrize("days", ["-1", "61", "nhiều", ""])
def test_invalid_number_of_days_is_explained(admin_client, db_session, days):
    response = admin_client.post(
        "/admin/scenes/themes/christmas", data={"days_before": days, "days_after": "0"}
    )
    assert response.status_code == 400
    assert "Số ngày là số nguyên từ 0 đến 60." in response.text
    assert load_schedule(db_session).settings == {}


def test_chosen_theme_is_shown_to_everyone_until_calendar_is_followed(admin_client):
    admin_client.post(
        "/admin/scenes/show", data={"theme_key": "mid_autumn", "shown_until": "24/12/2026"}
    )
    with TestClient(create_app()) as visitor:
        assert 'data-theme="mid_autumn"' in visitor.get("/").text
        admin_client.post("/admin/scenes/follow-calendar")
        assert 'data-theme="christmas"' in visitor.get("/").text


@pytest.mark.parametrize(
    ("shown_until", "message"),
    [("mai", "Ngày viết theo dạng ngày/tháng/năm"), ("21/12/2026", "Ngày này đã qua")],
)
def test_invalid_end_day_is_explained(admin_client, db_session, shown_until, message):
    response = admin_client.post(
        "/admin/scenes/show", data={"theme_key": "mid_autumn", "shown_until": shown_until}
    )
    assert response.status_code == 400
    assert message in response.text
    assert load_schedule(db_session).choice is None


def test_unknown_theme_is_not_found(admin_client):
    form = {"theme_key": "khong-co", "days_before": "1", "days_after": "1"}
    for path in ("/admin/scenes/themes/khong-co", "/admin/scenes/show", "/admin/scenes/preview"):
        assert admin_client.post(path, data=form).status_code == 404


def test_preview_changes_only_the_admins_browser(admin_client, db_session):
    page = admin_client.post("/admin/scenes/preview", data={"theme_key": "vu_lan"}).text
    assert 'data-theme="vu_lan"' in page
    assert "/scene-preview/stop" in page
    with TestClient(create_app()) as visitor:
        page = visitor.get("/").text
        assert 'data-theme="christmas"' in page
        assert "/scene-preview/stop" not in page
    assert list_recent_actions(db_session) == []

    admin_client.post("/scene-preview/stop")
    assert 'data-theme="christmas"' in admin_client.get("/").text


def test_preview_can_be_stopped_after_logging_out(admin_client):
    admin_client.post("/admin/scenes/preview", data={"theme_key": "vu_lan"})
    admin_client.post("/logout")
    assert 'data-theme="vu_lan"' in admin_client.get("/").text
    admin_client.post("/scene-preview/stop")
    assert 'data-theme="christmas"' in admin_client.get("/").text


def test_labels_belong_to_the_right_year(admin_client):
    this_year = admin_client.get("/admin/scenes?year=2026").text
    next_year = admin_client.get("/admin/scenes?year=2027").text
    assert ("Đang hiện</span>" in this_year, "Tiếp theo</span>" in this_year) == (True, False)
    assert ("Đang hiện</span>" in next_year, "Tiếp theo</span>" in next_year) == (False, True)
