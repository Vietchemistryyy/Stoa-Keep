"""Báo tin bị bỏ lỡ khi vào lại app, và chỗ bắt đầu của chúng khi mở cuộc trò chuyện."""

from datetime import timedelta

import pytest

from stoa_keep.core.clock import utc_now
from stoa_keep.core.push import pause_push
from stoa_keep.modules.groups import conversations, service


@pytest.fixture
def binh(make_user):
    return make_user("binh@example.com")


@pytest.fixture
def make_group(db_session, logged_in_client, binh):
    """Nhóm có Bình và người đang đăng nhập, người đang đăng nhập đã đọc hết."""

    def make(name: str) -> int:
        group_id = service.create_group(db_session, binh.id, name).id
        service.add_members(db_session, binh.id, group_id, [logged_in_client.user.id], None)
        logged_in_client.get(f"/groups/{group_id}")
        return group_id

    return make


def test_card_lists_every_conversation_with_missed_messages(
    db_session, logged_in_client, binh, make_group
):
    family, work, read = make_group("Nhà mình"), make_group("<b>Việc"), make_group("Đã đọc")
    for group_id in [family, family, work]:
        service.send_message(db_session, binh.id, group_id, "Chuyện riêng")
    card = logged_in_client.get("/groups/partials/missed").text
    assert "Bạn có tin nhắn chưa đọc" in card
    assert f'href="/groups/{family}"' in card and "2 tin chưa đọc" in card
    assert "&lt;b&gt;Việc" in card
    assert f'href="/groups/{read}"' not in card
    assert "Chuyện riêng" not in card


def test_card_shows_three_conversations_and_counts_the_rest(
    db_session, logged_in_client, binh, make_group
):
    for name in ["Một", "Hai", "Ba", "Bốn", "Năm"]:
        service.send_message(db_session, binh.id, make_group(name), "Chào")
    card = logged_in_client.get("/groups/partials/missed").text
    assert card.count("data-message-alert=") == 3
    assert "Còn 2 cuộc trò chuyện khác" in card


def test_no_card_when_everything_is_read_muted_or_paused(
    db_session, logged_in_client, binh, make_group
):
    group_id = make_group("Nhà mình")
    assert logged_in_client.get("/groups/partials/missed").status_code == 204
    service.send_message(db_session, binh.id, group_id, "Chào")
    assert logged_in_client.get("/groups/partials/missed").status_code == 200
    conversations.mute(db_session, logged_in_client.user, group_id, "day")
    assert logged_in_client.get("/groups/partials/missed").status_code == 204
    other_id = make_group("Nhóm khác")
    service.send_message(db_session, binh.id, other_id, "Chào")
    pause_push(db_session, logged_in_client.user, "hour")
    assert logged_in_client.get("/groups/partials/missed").status_code == 204


@pytest.mark.parametrize("address", ["/groups/{}", "/groups/{}/partials/window"])
def test_opened_conversation_points_to_the_first_missed_message_once(
    db_session, logged_in_client, binh, make_group, address
):
    group_id = make_group("Nhà mình")
    started_at = utc_now() - timedelta(hours=2)
    first, *_ = [  # nhiều hơn một trang tin, mỗi phút một tin để không bị coi là gửi quá nhanh
        service.send_message(
            db_session, binh.id, group_id, "Chào", now=started_at + timedelta(minutes=minute)
        )
        for minute in range(60)
    ]
    page = logged_in_client.get(address.format(group_id)).text
    assert f'data-first-id="{first.id}" data-count="60"' in page
    assert f'id="message-{first.id}"' not in page
    again = logged_in_client.get(address.format(group_id)).text
    assert 'id="jump-to-missed"' in again and "data-first-id" not in again


def test_own_and_deleted_messages_are_not_missed(db_session, logged_in_client, binh, make_group):
    group_id, user_id = make_group("Nhà mình"), logged_in_client.user.id
    service.send_message(db_session, user_id, group_id, "Của mình")
    deleted = service.send_message(db_session, binh.id, group_id, "Gửi nhầm")
    service.delete_message(db_session, binh.id, group_id, deleted.id)
    assert conversations.find_missed_messages(db_session, user_id, group_id) is None
    kept = service.send_message(db_session, binh.id, group_id, "Chào")
    missed = conversations.find_missed_messages(db_session, user_id, group_id)
    assert missed == conversations.MissedMessages(first_id=kept.id, count=1)


def test_page_of_older_messages_has_no_button_for_missed_ones(
    db_session, logged_in_client, binh, make_group
):
    group_id = make_group("Nhà mình")
    message = service.send_message(db_session, binh.id, group_id, "Chào")
    page = logged_in_client.get(f"/groups/{group_id}?before={message.id + 1}").text
    assert 'id="jump-to-missed"' not in page


def test_card_never_covers_the_full_screen_chat_on_a_phone(client):
    styles = client.get("/static/notifications.css").text
    assert (
        ":root:has(.chat-page, .chat-only-page, .chat-window-panel:not([hidden]))"
        " .missed-messages { display: none; }"
    ) in styles
