from datetime import UTC, datetime, timedelta

import pytest

from stoa_keep.modules.groups import conversations, service

NOON = datetime(2026, 12, 23, 5, tzinfo=UTC)


@pytest.fixture
def viet(logged_in_client):
    """Người đang đăng nhập trong các test qua trang web."""
    return logged_in_client.user


@pytest.fixture
def lan(make_user):
    return make_user("lan@example.com")


@pytest.fixture
def minh(make_user):
    return make_user("minh@example.com")


@pytest.fixture
def direct_id(db_session, viet, lan) -> int:
    return conversations.open_direct_chat(db_session, viet.id, lan.id)


@pytest.fixture
def group_id(db_session, viet, lan) -> int:
    group_id = service.create_group(db_session, viet.id, "Nhà mình").id
    service.add_members(db_session, viet.id, group_id, [lan.id], None)
    return group_id


# ---------- Chat riêng ----------


def test_both_people_share_one_direct_chat(db_session, viet, lan, direct_id):
    assert conversations.open_direct_chat(db_session, lan.id, viet.id) == direct_id
    service.send_message(db_session, viet.id, direct_id, "Mai rảnh không?")
    [for_lan] = conversations.list_conversations(db_session, lan.id)
    assert (for_lan.name, for_lan.is_direct, for_lan.unread_count) == (viet.shown_name, True, 1)
    [notification] = conversations.unread_notifications(db_session, lan)
    assert notification.title == viet.shown_name


def test_empty_direct_chat_is_listed_only_while_it_is_open(db_session, viet, lan, direct_id):
    assert conversations.list_conversations(db_session, viet.id) == []
    assert conversations.list_conversations(db_session, lan.id) == []
    [opened] = conversations.list_conversations(db_session, viet.id, current_id=direct_id)
    assert opened.name == "lan"


def test_nobody_can_be_added_to_or_removed_from_a_direct_chat(
    db_session, logged_in_client, viet, lan, minh, direct_id
):
    for user in (viet, lan):
        with pytest.raises(service.GroupLeadRequiredError):
            service.add_members(db_session, user.id, direct_id, [minh.id], None)
        with pytest.raises(service.GroupLeadRequiredError):
            service.remove_member(db_session, user.id, direct_id, lan.id)
    with pytest.raises(service.GroupNotFoundError):
        service.read_older_messages(db_session, minh.id, direct_id, 100)
    page = logged_in_client.get(f"/groups/{direct_id}").text
    assert "Thêm người" not in page and "Rời nhóm" not in page


def test_direct_chat_with_yourself_or_a_locked_account_is_refused(
    db_session, logged_in_client, viet, lan
):
    lan.locked_at = NOON
    db_session.add(lan)
    db_session.commit()
    for user_id in (viet.id, lan.id, 999):
        response = logged_in_client.post("/groups/direct", data={"user_id": user_id})
        assert response.status_code == 404


def test_direct_chats_do_not_count_toward_the_group_limit(db_session, viet, direct_id):
    for number in range(20):
        service.create_group(db_session, viet.id, f"Nhóm {number}")
    with pytest.raises(service.InvalidGroupNameError):
        service.create_group(db_session, viet.id, "Nhóm thừa")


def test_direct_chat_survives_when_the_other_account_is_deleted(db_session, viet, lan, direct_id):
    service.send_message(db_session, viet.id, direct_id, "Còn đó không?")
    db_session.delete(lan)
    db_session.commit()
    [left] = conversations.list_conversations(db_session, viet.id)
    assert left.name == "Tài khoản đã xóa"


# ---------- Danh sách ----------


def test_most_recent_conversation_comes_first_with_its_last_message(
    db_session, viet, lan, direct_id, group_id
):
    service.send_message(db_session, lan.id, group_id, "Tin nhóm :yêu:", now=NOON)
    later = NOON + timedelta(minutes=1)
    service.send_message(db_session, viet.id, direct_id, "Tin riêng", now=later)
    direct, group = conversations.list_conversations(db_session, viet.id)
    assert (direct.id, direct.last_message.is_mine, direct.last_active_at) == (
        direct_id,
        True,
        later,
    )
    assert group.last_message.author_name == "lan"
    assert group.last_message.body_parts == ["Tin nhóm ", service.BUILTIN_EMOJI[1]]


def test_last_message_that_was_not_shared_stays_hidden(db_session, viet, minh, group_id):
    service.send_message(db_session, viet.id, group_id, "Chuyện cũ")
    service.add_members(db_session, viet.id, group_id, [minh.id], 0)
    [conversation] = conversations.list_conversations(db_session, minh.id)
    assert conversation.last_message.body_parts == ["viet đã thêm bạn, không chia sẻ tin cũ"]


def test_search_finds_conversations_and_other_people(
    db_session, logged_in_client, lan, minh, direct_id, group_id
):
    service.send_message(db_session, lan.id, direct_id, "Chào")
    list_url = "/groups/partials/list"
    found = logged_in_client.get(list_url, params={"find": "nha minh"}).text
    assert f'href="/groups/{group_id}"' in found and "Nhắn riêng hoặc kết bạn" not in found
    found = logged_in_client.get("/groups", params={"find": "minh"}).text
    assert f'name="user_id" value="{minh.id}"' in found and minh.email not in found
    # Đã có chat riêng thì không gợi ý thêm lần nữa
    found = logged_in_client.get(list_url, params={"find": "lan"}).text
    assert f'href="/groups/{direct_id}"' in found and "Nhắn riêng hoặc kết bạn" not in found
    page = logged_in_client.post("/groups/direct", data={"user_id": minh.id})
    assert page.status_code == 200 and '<h2 id="conversation-name">minh</h2>' in page.text


def test_favorite_changes_only_my_own_list(db_session, logged_in_client, viet, lan, group_id):
    button = logged_in_client.post(f"/groups/{group_id}/partials/favorite")
    assert 'aria-pressed="true"' in button.text
    assert button.headers["HX-Trigger"] == "conversations-changed"
    assert "favorite-mark" in logged_in_client.get("/groups").text
    assert conversations.list_conversations(db_session, viet.id)[0].is_favorite
    assert not conversations.list_conversations(db_session, lan.id)[0].is_favorite
    assert 'aria-pressed="false"' in logged_in_client.post(f"/groups/{group_id}/favorite").text


# ---------- Ghim tin ----------


def test_any_member_can_pin_and_everyone_sees_it(db_session, logged_in_client, viet, lan, group_id):
    first = service.send_message(db_session, viet.id, group_id, "Mật khẩu wifi")
    second = service.send_message(db_session, viet.id, group_id, "Hẹn 7 giờ")
    service.toggle_pin(db_session, lan.id, group_id, first.id, now=NOON)
    service.toggle_pin(db_session, lan.id, group_id, second.id, now=NOON + timedelta(minutes=1))
    pinned = service.list_pinned_messages(db_session, viet.id, group_id)
    assert [message.body for message in pinned] == ["Hẹn 7 giờ", "Mật khẩu wifi"]

    revision = second.created_revision
    changes = logged_in_client.get(
        f"/groups/{group_id}/partials/changes", params={"after": revision}
    ).text
    assert 'id="pinned-messages"' in changes and "2 tin ghim" in changes
    assert f'id="pin-{first.id}"' in changes

    url = f"/groups/{group_id}/partials/messages/{first.id}/pin"
    assert "1 tin ghim" in logged_in_client.post(url, data={"after": revision}).text
    service.delete_message(db_session, viet.id, group_id, second.id)
    assert service.list_pinned_messages(db_session, viet.id, group_id) == []


def test_pinned_message_that_was_not_shared_stays_hidden(db_session, viet, minh, group_id):
    message = service.send_message(db_session, viet.id, group_id, "Chuyện cũ")
    service.toggle_pin(db_session, viet.id, group_id, message.id)
    service.add_members(db_session, viet.id, group_id, [minh.id], 0)
    assert service.list_pinned_messages(db_session, minh.id, group_id) == []
    with pytest.raises(service.MessageNotFoundError):
        service.toggle_pin(db_session, minh.id, group_id, message.id)


def test_group_has_at_most_twenty_pinned_messages(db_session, logged_in_client, viet, group_id):
    for number in range(21):
        moment = NOON + timedelta(minutes=number)
        message = service.send_message(db_session, viet.id, group_id, f"Tin {number}", now=moment)
        if number < 20:
            service.toggle_pin(db_session, viet.id, group_id, message.id, now=moment)
    answer = logged_in_client.post(f"/groups/{group_id}/messages/{message.id}/pin")
    assert answer.status_code == 400 and "Đã ghim 20 tin" in answer.text
