import base64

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


def test_sound_choice_is_remembered(logged_in_client):
    assert 'value="true" checked' in logged_in_client.get("/profile").text
    page = logged_in_client.post("/notifications/sound").text  # bỏ chọn thì ô không được gửi
    assert 'name="plays_sound" value="true">' in page
    page = logged_in_client.post("/notifications/sound", data={"plays_sound": "true"}).text
    assert 'value="true" checked' in page


def test_service_worker_covers_the_whole_site(client):
    response = client.get("/service-worker.js")
    assert response.headers["content-type"].startswith("text/javascript")
    assert response.headers["cache-control"] == "no-cache"
