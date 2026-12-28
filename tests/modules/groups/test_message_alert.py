"""Thẻ báo tin mới hiện ngay trong trang đang mở."""

import pytest

from stoa_keep.core.push import pause_push
from stoa_keep.modules.groups import conversations, service
from stoa_keep.modules.groups.pushes import new_message_alert


@pytest.fixture
def binh(make_user):
    return make_user("binh@example.com")


@pytest.fixture
def group_id(db_session, logged_in_client, binh) -> int:
    group_id = service.create_group(db_session, binh.id, "Nhà mình").id
    service.add_members(db_session, binh.id, group_id, [logged_in_client.user.id], None)
    return group_id


def ask(client, group_id):
    return client.get(f"/groups/{group_id}/partials/alert")


def test_alert_shows_the_latest_unread_message_until_it_is_read(
    db_session, logged_in_client, binh, group_id
):
    logged_in_client.post("/notifications/choices", data={"shows_preview": "true"})
    assert "binh vừa thêm bạn vào nhóm" in ask(logged_in_client, group_id).text
    service.send_message(db_session, binh.id, group_id, "Tin cũ")
    service.send_message(db_session, binh.id, group_id, "<b>Tối nay ăn gì?</b>")
    alert = ask(logged_in_client, group_id).text
    assert f'href="/groups/{group_id}"' in alert
    assert "binh: &lt;b&gt;Tối nay ăn gì?&lt;/b&gt;" in alert
    assert "Tin cũ" not in alert

    logged_in_client.get(f"/groups/{group_id}")
    assert ask(logged_in_client, group_id).status_code == 204


def test_own_message_is_never_announced(db_session, logged_in_client, group_id):
    logged_in_client.get(f"/groups/{group_id}")
    service.send_message(db_session, logged_in_client.user.id, group_id, "Chào")
    assert ask(logged_in_client, group_id).status_code == 204


def test_muted_conversation_is_announced_only_when_mentioned(
    db_session, logged_in_client, binh, group_id
):
    conversations.mute(db_session, logged_in_client.user, group_id, "day")
    service.send_message(db_session, binh.id, group_id, "Chào")
    assert ask(logged_in_client, group_id).status_code == 204
    service.send_message(db_session, binh.id, group_id, "@viet xem nhé")
    assert "binh nhắc tới bạn" in ask(logged_in_client, group_id).text


def test_paused_user_gets_no_alert(db_session, logged_in_client, binh, group_id):
    service.send_message(db_session, binh.id, group_id, "Chào")
    pause_push(db_session, logged_in_client.user, "hour")
    assert new_message_alert(db_session, logged_in_client.user, group_id) is None


def test_alert_hides_content_by_default_and_sound_when_the_user_chose_so(
    db_session, logged_in_client, binh, group_id
):
    service.send_message(db_session, binh.id, group_id, "Chuyện riêng")
    assert "data-plays-sound" in ask(logged_in_client, group_id).text
    logged_in_client.post("/notifications/choices", data={})
    alert = ask(logged_in_client, group_id).text
    assert "Chuyện riêng" not in alert
    assert "binh vừa nhắn tin" in alert
    assert "data-plays-sound" not in alert


@pytest.mark.parametrize("path", ["/", "/expenses", "/groups", "/groups/window"])
def test_every_page_has_a_place_for_alerts(logged_in_client, path):
    assert "data-message-alerts" in logged_in_client.get(path).text


def test_invitation_to_enable_push_is_only_on_the_home_page(logged_in_client):
    assert "data-push-invitation" in logged_in_client.get("/").text
    assert "data-push-invitation" not in logged_in_client.get("/expenses").text
