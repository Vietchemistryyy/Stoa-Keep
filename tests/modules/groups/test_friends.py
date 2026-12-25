from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from stoa_keep.modules.groups import conversations, friend_router, friends, service

NOON = datetime(2026, 12, 25, 5, tzinfo=UTC)


@pytest.fixture
def viet(logged_in_client):
    """Người đang đăng nhập trong các test qua trang web."""
    return logged_in_client.user


@pytest.fixture
def lan(make_user):
    return make_user("lan@example.com")


@pytest.fixture
def pushes(monkeypatch) -> list:
    sent = []
    monkeypatch.setattr(friend_router, "send_push", lambda *arguments: sent.append(arguments))
    return sent


def ids(people) -> list[int]:
    return [person.id for person in people]


def test_request_becomes_a_friendship_once_accepted(db_session, viet, lan):
    assert not friends.send_friend_request(db_session, viet.id, lan.id)
    assert ids(friends.list_friendships(db_session, viet.id).sent) == [lan.id]
    assert ids(friends.list_friendships(db_session, lan.id).received) == [viet.id]
    friends.accept_friend_request(db_session, lan.id, viet.id, now=NOON)
    for user, friend in ((viet, lan), (lan, viet)):
        listed = friends.list_friendships(db_session, user.id)
        assert (ids(listed.friends), listed.sent, listed.received) == ([friend.id], [], [])


def test_inviting_someone_who_already_invited_me_makes_us_friends(db_session, viet, lan):
    friends.send_friend_request(db_session, viet.id, lan.id)
    assert friends.send_friend_request(db_session, lan.id, viet.id)
    assert ids(friends.list_friendships(db_session, viet.id).friends) == [lan.id]


def test_sender_cannot_accept_their_own_request(db_session, viet, lan):
    friends.send_friend_request(db_session, viet.id, lan.id)
    with pytest.raises(friends.FriendshipNotFoundError):
        friends.accept_friend_request(db_session, viet.id, lan.id)


def test_repeated_request_is_refused(db_session, viet, lan):
    friends.send_friend_request(db_session, viet.id, lan.id)
    with pytest.raises(friends.FriendRequestNotSentError, match="đã gửi lời mời"):
        friends.send_friend_request(db_session, viet.id, lan.id)
    friends.accept_friend_request(db_session, lan.id, viet.id)
    with pytest.raises(friends.FriendRequestNotSentError, match="đã là bạn bè"):
        friends.send_friend_request(db_session, viet.id, lan.id)


def test_cannot_invite_yourself_a_locked_or_a_missing_account(db_session, viet, lan):
    lan.locked_at = NOON
    db_session.add(lan)
    db_session.commit()
    for user_id in (viet.id, lan.id, 999):
        with pytest.raises(service.MemberNotFoundError):
            friends.send_friend_request(db_session, viet.id, user_id)


@pytest.mark.parametrize("remover", ["viet", "lan"])
def test_either_person_can_end_a_request_and_invite_again(db_session, viet, lan, remover):
    friends.send_friend_request(db_session, viet.id, lan.id)
    first, second = (viet, lan) if remover == "viet" else (lan, viet)
    friends.remove_friendship(db_session, first.id, second.id)
    with pytest.raises(friends.FriendshipNotFoundError):
        friends.remove_friendship(db_session, first.id, second.id)
    with pytest.raises(friends.FriendshipNotFoundError):
        friends.accept_friend_request(db_session, lan.id, viet.id)
    assert not friends.send_friend_request(db_session, viet.id, lan.id)


def test_at_most_fifty_requests_wait_for_an_answer(db_session, viet, make_user):
    people = [make_user(f"nguoi{number}@example.com") for number in range(51)]
    for person in people[:50]:
        friends.send_friend_request(db_session, viet.id, person.id)
    with pytest.raises(friends.FriendRequestNotSentError, match="50 lời mời"):
        friends.send_friend_request(db_session, viet.id, people[50].id)
    friends.accept_friend_request(db_session, people[0].id, viet.id)
    friends.send_friend_request(db_session, viet.id, people[50].id)


def test_strangers_can_still_write_and_ending_a_friendship_keeps_messages(db_session, viet, lan):
    chat_id = conversations.open_direct_chat(db_session, viet.id, lan.id)
    service.send_message(db_session, viet.id, chat_id, "Chào")
    friends.send_friend_request(db_session, viet.id, lan.id)
    friends.accept_friend_request(db_session, lan.id, viet.id)
    friends.remove_friendship(db_session, lan.id, viet.id)
    assert conversations.open_direct_chat(db_session, lan.id, viet.id) == chat_id
    [conversation] = conversations.list_conversations(db_session, lan.id)
    assert conversation.last_message.body_parts == ["Chào"]


def test_direct_messages_are_encrypted_in_the_database(db_session, viet, lan):
    chat_id = conversations.open_direct_chat(db_session, viet.id, lan.id)
    service.send_message(db_session, viet.id, chat_id, "chuyen-rieng")
    [stored] = db_session.exec(text("SELECT body FROM group_message")).all()
    assert stored.body.startswith("encrypted:v1:") and "chuyen-rieng" not in stored.body


def test_waiting_requests_are_one_notification_until_answered(db_session, viet, lan, make_user):
    minh = make_user("minh@example.com")
    friends.send_friend_request(db_session, lan.id, viet.id)
    friends.send_friend_request(db_session, minh.id, viet.id)
    [notification] = friends.request_notifications(db_session, viet)
    assert (notification.count, notification.detail) == (
        2,
        "minh và 1 người khác muốn kết bạn với bạn",
    )
    assert friends.request_notifications(db_session, lan) == []
    friends.accept_friend_request(db_session, viet.id, lan.id)
    friends.remove_friendship(db_session, viet.id, minh.id)
    assert friends.request_notifications(db_session, viet) == []


def test_deleting_an_account_removes_its_friendships(db_session, viet, lan):
    friends.send_friend_request(db_session, viet.id, lan.id)
    db_session.delete(lan)
    db_session.commit()
    assert friends.list_friendships(db_session, viet.id).sent == []


def test_finding_and_inviting_from_the_page_tells_the_receiver(
    db_session, logged_in_client, viet, lan, pushes
):
    page = logged_in_client.get("/groups/friends", params={"find": "lan"}).text
    assert "Kết bạn với lan" in page and lan.email not in page
    page = logged_in_client.post("/groups/friends", data={"user_id": lan.id}).text
    assert "Rút lời mời: lan" in page
    [(receiver_ids, push)] = pushes
    assert (receiver_ids, push.key, push.title) == ([lan.id], "friend-requests", "viet")
    # Đã có lời mời thì không gợi ý nữa, gửi lại thì không báo thêm lần nữa
    page = logged_in_client.get("/groups/friends", params={"find": "lan"}).text
    assert "Kết bạn với lan" not in page
    answer = logged_in_client.post("/groups/friends", data={"user_id": lan.id})
    assert answer.status_code == 400 and "đã gửi lời mời" in answer.text
    assert len(pushes) == 1


def test_accepting_from_the_page_tells_the_sender(db_session, logged_in_client, viet, lan, pushes):
    friends.send_friend_request(db_session, lan.id, viet.id)
    assert "muốn kết bạn với bạn" in logged_in_client.get("/groups").text
    page = logged_in_client.post(f"/groups/friends/{lan.id}/accept").text
    assert "Nhắn riêng cho lan" in page and "muốn kết bạn với bạn" not in page
    [(receiver_ids, push)] = pushes
    assert (receiver_ids, push.body) == ([lan.id], "Đã đồng ý kết bạn với bạn")
    page = logged_in_client.post(f"/groups/friends/{lan.id}/remove").text
    assert "Nhắn riêng cho lan" not in page


@pytest.mark.parametrize(
    "address", ["/groups", "/groups/partials/list", "/groups/partials/people-to-message"]
)
def test_search_results_offer_friendship_with_people_outside_my_groups(
    db_session, logged_in_client, viet, lan, address
):
    def search() -> str:
        return logged_in_client.get(address, params={"find": "lan"}).text

    assert "Kết bạn với lan" in search()
    friends.send_friend_request(db_session, lan.id, viet.id)
    assert "Đồng ý kết bạn với lan" in search()
    friends.accept_friend_request(db_session, viet.id, lan.id)
    assert "Kết bạn với lan" not in search() and "Đồng ý kết bạn" not in search()


def test_befriending_from_search_results_answers_with_the_new_state(
    logged_in_client, lan, make_user, db_session, viet, pushes
):
    def press(user_id: int):
        return logged_in_client.post("/groups/friends/partials/request", data={"user_id": user_id})

    assert "Đã gửi lời mời" in press(lan.id).text
    assert "Đã gửi lời mời" in press(lan.id).text  # bấm lại từ trang cũ thì không báo thêm lần nữa
    minh = make_user("minh@example.com")
    friends.send_friend_request(db_session, minh.id, viet.id)
    assert "Bạn bè" in press(minh.id).text
    assert [(receivers, push.body) for receivers, push in pushes] == [
        ([lan.id], "Muốn kết bạn với bạn"),
        ([minh.id], "Đã đồng ý kết bạn với bạn"),
    ]
    assert press(999).status_code == 404


def test_search_results_say_why_a_request_was_not_sent(
    db_session, logged_in_client, viet, lan, make_user
):
    for number in range(50):
        person = make_user(f"nguoi{number}@example.com")
        friends.send_friend_request(db_session, viet.id, person.id)
    answer = logged_in_client.post("/groups/friends/partials/request", data={"user_id": lan.id})
    assert "50 lời mời" in answer.text and "Kết bạn với lan" in answer.text


def test_adding_friends_comes_first_on_the_friends_page(db_session, logged_in_client, viet, lan):
    friends.send_friend_request(db_session, viet.id, lan.id)
    friends.accept_friend_request(db_session, lan.id, viet.id)
    page = logged_in_client.get("/groups/friends").text
    assert page.index("Thêm bạn") < page.index("Nhắn riêng cho lan")
    assert "không cần chung nhóm" in page


def test_people_with_the_same_name_are_told_apart_by_email(db_session, logged_in_client, make_user):
    for email in ("minh.tran@example.com", "minh.tuan@example.com"):
        person = make_user(email)
        person.display_name = "Minh"
        db_session.add(person)
    db_session.commit()
    page = logged_in_client.get("/groups/friends", params={"find": "minh.tr"}).text
    assert "minh.tr***@example.com" in page and "minh.tran@example.com" not in page
    assert page.count("Kết bạn với Minh") == 1


def test_pasting_a_whole_email_finds_exactly_that_person(logged_in_client, make_user):
    make_user("minh.tran@example.com")
    make_user("minh.tran2@example.com")
    page = logged_in_client.get("/groups/friends", params={"find": "  Minh.Tran@example.com "}).text
    assert "Kết bạn với minh.tran" in page and "Kết bạn với minh.tran2" not in page


def test_repeating_an_invitation_notifies_the_receiver_once(logged_in_client, lan, pushes):
    for _ in range(3):
        logged_in_client.post("/groups/friends", data={"user_id": lan.id})
        logged_in_client.post(f"/groups/friends/{lan.id}/remove")
    assert [receiver_ids for receiver_ids, _ in pushes] == [[lan.id]]


@pytest.mark.parametrize(
    "address", ["/groups", "/groups/friends", "/groups/partials/people-to-message"]
)
def test_page_says_when_email_search_is_paused(logged_in_client, address):
    for number in range(30):
        page = logged_in_client.get(address, params={"find": f"{number:02d}-khong-co-ai"}).text
        assert ("chỉ tìm được theo tên" in page) == (number == 29)
