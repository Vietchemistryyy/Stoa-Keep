import re

import pytest

from stoa_keep.modules.feedback import service as feedback
from stoa_keep.modules.feedback.schemas import FeedbackDraft
from stoa_keep.modules.groups import service as groups


@pytest.fixture
def sender(make_user):
    return make_user("sender@example.com")


@pytest.fixture
def group_id(db_session, logged_in_client, sender) -> int:
    group_id = groups.create_group(db_session, sender.id, "Nhà mình").id
    groups.add_members(db_session, sender.id, group_id, [logged_in_client.user.id], None)
    logged_in_client.get(f"/groups/{group_id}")  # đã đọc dòng báo mình vừa được thêm vào nhóm
    return group_id


def shown_version(html: str) -> str:
    match = re.search(r'id="notifications-version"[^>]*value="([^"]*)"', html)
    assert match, "Trang không có chuông thông báo"
    return match[1]


def check_again(client, version):
    return client.get("/partials/notifications", params={"version": version})


def test_new_message_appears_on_a_page_that_is_already_open(
    db_session, logged_in_client, sender, group_id
):
    version = shown_version(logged_in_client.get("/expenses").text)
    unchanged = check_again(logged_in_client, version)
    assert (unchanged.status_code, unchanged.text) == (204, "")

    groups.send_message(db_session, sender.id, group_id, "Tối nay ăn gì?")
    updated = check_again(logged_in_client, version)
    assert updated.status_code == 200
    assert f'data-notification="group-{group_id}" data-count="1"' in updated.text
    assert "Nhà mình" in updated.text
    assert "Tối nay ăn gì?" not in updated.text
    assert check_again(logged_in_client, shown_version(updated.text)).status_code == 204


def test_opening_the_group_clears_its_notification_on_that_same_page(
    db_session, logged_in_client, sender, group_id
):
    groups.send_message(db_session, sender.id, group_id, "Tối nay ăn gì?")
    assert "1 mục chưa xem" in logged_in_client.get("/").text
    assert shown_version(logged_in_client.get(f"/groups/{group_id}").text) == ""


def test_only_admin_is_told_about_waiting_feedback(
    db_session, logged_in_client, sender, make_user, password, log_in
):
    feedback.send_feedback(db_session, sender.id, FeedbackDraft(kind="idea", content="Chế độ tối"))
    assert shown_version(check_again(logged_in_client, "none").text) == ""

    admin = make_user("admin@example.com")
    admin.is_admin = True
    db_session.commit()
    log_in(logged_in_client, admin.email, password)
    page = logged_in_client.get("/").text
    assert shown_version(page) == "feedback:1"
    assert 'href="/admin/feedback" class="menu-item" data-notification="feedback"' in page


def test_guest_cannot_read_notifications(client):
    response = client.get("/partials/notifications", follow_redirects=False)
    assert (response.status_code, response.headers["location"][:6]) == (303, "/login")


def test_temporary_password_page_has_no_bell(db_session, client, make_user, password, log_in):
    user = make_user("temporary@example.com")
    user.must_change_password = True
    db_session.commit()
    log_in(client, user.email, password)
    assert "notification-menu" not in client.get("/password").text
