import base64

import pytest
from sqlmodel import select

from stoa_keep.core.push import PushDevice, push_public_key

DEVICE = {
    "endpoint": "https://updates.push.services.mozilla.com/wpush/v2/thiet-bi",
    "public_key": push_public_key(),  # khóa P-256 hợp lệ nào cũng được
    "auth_secret": base64.urlsafe_b64encode(bytes(range(16))).rstrip(b"=").decode(),
}


def test_browser_registers_and_logout_forgets_it(db_session, logged_in_client):
    assert logged_in_client.post("/notifications/device", data=DEVICE).status_code == 204
    [device] = db_session.exec(select(PushDevice)).all()
    assert device.user_id == logged_in_client.user.id
    logged_in_client.post("/logout")
    db_session.expire_all()
    assert db_session.exec(select(PushDevice)).all() == []


def test_browser_can_turn_notifications_off(db_session, logged_in_client):
    logged_in_client.post("/notifications/device", data=DEVICE)
    assert logged_in_client.post("/notifications/device/remove").status_code == 204
    assert db_session.exec(select(PushDevice)).all() == []


def test_unknown_push_service_is_refused(logged_in_client):
    device = {**DEVICE, "endpoint": "https://example.com/1"}
    assert logged_in_client.post("/notifications/device", data=device).status_code == 400


def test_guest_cannot_register(client):
    response = client.post("/notifications/device", data=DEVICE, follow_redirects=False)
    assert response.headers["location"].startswith("/login")


def test_choices_are_remembered(logged_in_client):
    page = logged_in_client.get("/notifications").text
    assert 'name="plays_sound" value="true" checked' in page
    assert 'name="shows_preview" value="true">' in page  # nội dung tin ẩn sẵn (#235)
    page = logged_in_client.post("/notifications/choices", data={"shows_preview": "true"}).text
    assert 'name="shows_preview" value="true" checked' in page
    page = logged_in_client.post("/notifications/choices", data={"plays_sound": "true"}).text
    assert 'name="plays_sound" value="true" checked' in page
    assert 'name="shows_preview" value="true">' in page  # bỏ chọn thì ô không được gửi


def test_pause_is_shown_and_can_be_lifted(logged_in_client):
    page = logged_in_client.post("/notifications/pause", data={"duration": "hour"}).text
    assert "Đang tạm im tới" in page
    page = logged_in_client.post("/notifications/pause", data={"duration": "none"}).text
    assert "Đang tạm im tới" not in page


def test_pause_without_an_end_says_so(logged_in_client):
    page = logged_in_client.post("/notifications/pause", data={"duration": "forever"}).text
    assert "Đang tạm im tới khi bạn bật lại." in page
    assert "Bật lại ngay" in page


def test_service_worker_covers_the_whole_site(client):
    response = client.get("/service-worker.js")
    assert response.headers["content-type"].startswith("text/javascript")
    assert response.headers["cache-control"] == "no-cache"


def test_notification_page_is_one_click_away_from_every_page(logged_in_client):
    page = logged_in_client.get("/expenses").text
    assert page.count('href="/notifications" class="menu-item"') == 2  # menu tài khoản và chuông
    assert 'href="/notifications"' in logged_in_client.get("/profile").text


@pytest.mark.parametrize("path", ["/groups", "/groups/window"])
def test_chat_list_invites_to_enable_push(logged_in_client, path):
    assert 'class="push-strip"' in logged_in_client.get(path).text


def test_check_says_when_the_server_does_not_know_this_browser(logged_in_client):
    assert logged_in_client.post("/notifications/test").text == "unregistered"
