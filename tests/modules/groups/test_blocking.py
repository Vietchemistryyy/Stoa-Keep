"""Chặn người dùng (ADR-0051)."""

from datetime import UTC, datetime

import pytest

from stoa_keep.modules.groups import conversations, friends, service
from stoa_keep.modules.groups.presence import list_presence

NOON = datetime(2026, 12, 29, 5, tzinfo=UTC)


@pytest.fixture
def viet(logged_in_client):
    """Người đang đăng nhập trong các test qua trang web, và là người chặn."""
    return logged_in_client.user


@pytest.fixture
def lan(make_user):
    return make_user("lan@example.com")


@pytest.fixture
def chat_id(db_session, viet, lan) -> int:
    return conversations.open_direct_chat(db_session, viet.id, lan.id)


@pytest.fixture
def group_id(db_session, viet, lan) -> int:
    return service.create_group(db_session, viet.id, "Nhà mình", [lan.id]).id


def test_neither_person_can_write_but_both_still_read(db_session, viet, lan, chat_id):
    service.send_message(db_session, lan.id, chat_id, "Chào")
    friends.block_person(db_session, viet.id, lan.id)
    for user, reason in ((viet, "Bạn đã chặn"), (lan, "Bạn không nhắn được")):
        with pytest.raises(service.MessageNotSentError, match=reason):
            service.send_message(db_session, user.id, chat_id, "Nữa")
        page = service.read_latest_messages(db_session, user.id, chat_id, 100)
        assert [message.body for message in page.messages] == ["Chào"]


def test_old_messages_cannot_be_used_to_reach_the_blocker(db_session, viet, lan, chat_id, group_id):
    message = service.send_message(db_session, lan.id, chat_id, "Chào")
    in_group = service.send_message(db_session, lan.id, group_id, "Tin nhóm")
    friends.block_person(db_session, viet.id, lan.id)
    with pytest.raises(service.MessageNotEditedError):
        service.edit_message(db_session, lan.id, chat_id, message.id, "Chữ khác")
    with pytest.raises(service.MessageNotPinnedError):
        service.toggle_pin(db_session, lan.id, chat_id, message.id)
    with pytest.raises(service.DirectChatBlockedError):
        service.toggle_reaction(db_session, lan.id, chat_id, message.id, "yêu")
    with pytest.raises(service.MessageNotSentError):
        service.forward_message(db_session, lan.id, group_id, in_group.id, chat_id)
    assert service.delete_message(db_session, lan.id, chat_id, message.id).is_deleted


def test_shared_groups_are_not_affected(db_session, viet, lan, group_id):
    friends.block_person(db_session, viet.id, lan.id)
    message = service.send_message(db_session, lan.id, group_id, "Tối nay ăn gì")
    service.toggle_reaction(db_session, viet.id, group_id, message.id, "yêu")
    service.send_message(db_session, viet.id, group_id, "Phở")


def test_blocking_ends_the_friendship_and_stops_new_requests(db_session, viet, lan):
    friends.send_friend_request(db_session, lan.id, viet.id)
    friends.accept_friend_request(db_session, viet.id, lan.id)
    friends.block_person(db_session, viet.id, lan.id)
    assert friends.list_relations(db_session, viet.id) == {}
    for sender, receiver in ((viet, lan), (lan, viet)):
        with pytest.raises(friends.FriendRequestNotSentError):
            friends.send_friend_request(db_session, sender.id, receiver.id)


def test_blocking_removes_a_waiting_request_from_the_bell(db_session, viet, lan):
    friends.send_friend_request(db_session, lan.id, viet.id)
    friends.block_person(db_session, viet.id, lan.id)
    assert friends.request_notifications(db_session, viet) == []


def test_neither_person_finds_the_other(db_session, viet, lan, group_id):
    own_group_id = service.create_group(db_session, lan.id, "Nhóm của Lan").id
    assert friends.find_new_friends(db_session, viet.id, "lan")
    friends.block_person(db_session, viet.id, lan.id)
    assert friends.find_new_friends(db_session, viet.id, "lan") == []
    assert friends.find_new_friends(db_session, lan.id, "viet") == []
    assert conversations.find_conversations(db_session, lan.id, "viet")[1] == []
    assert service.suggest_members(db_session, lan.id, own_group_id, "viet") == []


def test_neither_person_can_put_the_other_in_a_group(db_session, viet, lan):
    group_id = service.create_group(db_session, lan.id, "Nhóm của Lan").id
    friends.block_person(db_session, viet.id, lan.id)
    with pytest.raises(service.MemberNotAddedError, match="không thêm được"):
        service.add_members(db_session, lan.id, group_id, [viet.id], None)
    with pytest.raises(service.MemberNotAddedError, match="không thêm được"):
        service.create_group(db_session, viet.id, "Nhóm mới", [lan.id])


def test_neither_person_sees_when_the_other_is_active(db_session, viet, lan, group_id):
    for user in (viet, lan):
        user.last_active_at = NOON
        db_session.add(user)
    db_session.commit()
    assert list_presence(db_session, lan.id, NOON)[viet.id].is_active
    friends.block_person(db_session, viet.id, lan.id)
    assert list_presence(db_session, lan.id, NOON)[viet.id].label == ""
    assert list_presence(db_session, viet.id, NOON)[lan.id].label == ""


def test_unblocking_allows_writing_again_without_restoring_the_friendship(
    db_session, viet, lan, chat_id
):
    friends.send_friend_request(db_session, lan.id, viet.id)
    friends.accept_friend_request(db_session, viet.id, lan.id)
    friends.block_person(db_session, viet.id, lan.id)
    friends.block_person(db_session, viet.id, lan.id)  # bấm hai lần vẫn chỉ là một lần chặn
    friends.unblock_person(db_session, viet.id, lan.id)
    service.send_message(db_session, lan.id, chat_id, "Chào lại")
    assert friends.list_relations(db_session, viet.id) == {}


def test_each_person_lifts_only_their_own_block(db_session, viet, lan, chat_id):
    friends.block_person(db_session, viet.id, lan.id)
    with pytest.raises(friends.BlockNotFoundError):
        friends.unblock_person(db_session, lan.id, viet.id)
    friends.block_person(db_session, lan.id, viet.id)
    friends.unblock_person(db_session, viet.id, lan.id)
    with pytest.raises(service.MessageNotSentError, match="Bạn không nhắn được"):
        service.send_message(db_session, viet.id, chat_id, "Chào")


def test_only_the_blocker_sees_the_block_in_their_list(db_session, viet, lan):
    friends.block_person(db_session, viet.id, lan.id)
    assert [person.id for person in friends.list_blocked_people(db_session, viet.id)] == [lan.id]
    assert friends.list_blocked_people(db_session, lan.id) == []


def test_cannot_block_yourself_or_a_missing_account(db_session, viet):
    for user_id in (viet.id, 999):
        with pytest.raises(service.MemberNotFoundError):
            friends.block_person(db_session, viet.id, user_id)


def test_deleting_an_account_removes_its_blocks(db_session, viet, lan):
    friends.block_person(db_session, viet.id, lan.id)
    db_session.delete(lan)
    db_session.commit()
    assert friends.list_blocked_people(db_session, viet.id) == []


def test_blocking_from_a_group_card_keeps_the_card_open(logged_in_client, lan, group_id):
    address = f"/groups/{group_id}/partials/people/{lan.id}"
    assert "Chặn lan" in logged_in_client.get(address).text
    card = logged_in_client.post(f"{address}/block").text
    assert "Bỏ chặn" in card and "Nhắn riêng</button>" not in card and "Kết bạn" not in card
    card = logged_in_client.post(f"{address}/unblock").text
    assert "Nhắn riêng</button>" in card and "Bỏ chặn" not in card


def test_blocking_in_a_direct_chat_replaces_the_message_box(logged_in_client, lan, chat_id):
    address = f"/groups/{chat_id}/partials/people/{lan.id}"
    assert logged_in_client.post(f"{address}/block").headers["HX-Refresh"] == "true"
    page = logged_in_client.get(f"/groups/{chat_id}").text
    assert "Bạn đã chặn lan" in page and 'id="message-form"' not in page
    assert "Bỏ chặn" in logged_in_client.get(f"/groups/{chat_id}/info").text
    answer = logged_in_client.post(f"{address}/unblock", data={"in_window": "true"})
    assert answer.headers["HX-Retarget"] == "#chat-window-content"
    assert 'id="message-form"' in answer.text


def test_blocked_person_is_not_told_who_blocked_them(
    db_session, logged_in_client, viet, lan, chat_id
):
    friends.block_person(db_session, lan.id, viet.id)
    page = logged_in_client.get(f"/groups/{chat_id}").text
    assert "Bạn không nhắn được cho người này" in page and 'id="message-form"' not in page
    assert "Bỏ chặn" not in page and "Bạn đã chặn" not in page
    card = logged_in_client.get(f"/groups/{chat_id}/partials/people/{lan.id}").text
    assert "Bạn đã chặn" not in card


def test_blocking_a_request_and_unblocking_from_the_friends_page(
    db_session, logged_in_client, viet, lan
):
    friends.send_friend_request(db_session, lan.id, viet.id)
    page = logged_in_client.get("/groups/friends").text
    assert "Chặn lan" in page
    # form-messages.js không gửi kèm giá trị của nút bấm, nên id phải nằm trong ô ẩn
    assert f'type="hidden" name="user_id" value="{lan.id}"' in page
    page = logged_in_client.post("/groups/friends/blocks", data={"user_id": lan.id}).text
    assert "Bỏ chặn lan" in page and "Lời mời kết bạn</h2>" not in page
    page = logged_in_client.post(f"/groups/friends/{lan.id}/unblock").text
    assert "Bỏ chặn lan" not in page
