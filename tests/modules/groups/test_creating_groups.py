"""Tạo nhóm: đặt tên và chọn người trên cùng một màn hình (#279)."""

import pytest

from stoa_keep.modules.groups import conversations, friends, router, service


@pytest.fixture
def lan(make_user):
    return make_user("lan@example.com")


@pytest.fixture
def minh(make_user):
    return make_user("minh@example.com")


@pytest.fixture
def pushes(monkeypatch):
    sent = []
    monkeypatch.setattr(router, "send_push", lambda *push: sent.append(push))
    return sent


def test_group_is_created_with_everyone_chosen(logged_in_client, db_session, lan, minh, pushes):
    page = logged_in_client.post("/groups", data={"name": "Nhà mình", "chosen": [lan.id, minh.id]})
    assert page.status_code == 200 and "3 người" in page.text
    assert "Bạn đã thêm lan và minh" in page.text and "không chia sẻ tin cũ" not in page.text
    group_id = int(page.url.path.rpartition("/")[2])
    members = service.list_members(db_session, logged_in_client.user.id, group_id)
    assert [(member.user_id, member.is_lead) for member in members] == [
        (logged_in_client.user.id, True),
        (lan.id, False),
        (minh.id, False),
    ]
    [(receiver_ids, push)] = pushes
    assert receiver_ids == [lan.id, minh.id] and push.title == "Nhà mình"


def test_chosen_person_sees_one_unread_line_about_being_added(logged_in_client, db_session, lan):
    service.create_group(db_session, logged_in_client.user.id, "Nhà mình", [lan.id])
    [notification] = conversations.unread_notifications(db_session, lan)
    assert (notification.detail, notification.count) == ("Bạn vừa được thêm vào nhóm", 1)


def test_group_without_anyone_chosen_notifies_nobody(logged_in_client, pushes):
    assert "1 người" in logged_in_client.post("/groups", data={"name": "Một mình"}).text
    assert pushes == []


def test_no_group_is_created_when_one_person_cannot_be_added(
    logged_in_client, db_session, lan, minh, pushes
):
    for number in range(20):
        service.create_group(db_session, minh.id, f"Nhóm {number}")
    page = logged_in_client.post("/groups", data={"name": "Nhà mình", "chosen": [lan.id, minh.id]})
    assert page.status_code == 400 and "minh đang ở trong quá nhiều nhóm" in page.text
    # Những gì đã điền vẫn còn
    assert 'value="Nhà mình"' in page.text and page.text.count(" checked>") == 2
    assert conversations.list_conversations(db_session, logged_in_client.user.id) == []
    assert pushes == []


def test_new_group_has_at_most_thirty_people(logged_in_client, db_session, make_user):
    others = [make_user(f"nguoi-{number}@example.com").id for number in range(30)]
    with pytest.raises(service.MemberNotAddedError, match="tối đa 30 người"):
        service.create_group(db_session, logged_in_client.user.id, "Nhà mình", others)
    group = service.create_group(db_session, logged_in_client.user.id, "Nhà mình", others[:29])
    assert len(service.list_members(db_session, logged_in_client.user.id, group.id)) == 30


def test_typing_a_name_without_choosing_anyone_does_not_create_the_group(
    logged_in_client, db_session, lan
):
    page = logged_in_client.post("/groups", data={"name": "Nhà mình", "person": "lan"})
    assert page.status_code == 400 and "Bạn chưa chọn ai" in page.text
    assert f'name="chosen" value="{lan.id}"' in page.text  # không có JavaScript thì chọn ở đây
    assert conversations.list_conversations(db_session, logged_in_client.user.id) == []


def test_friends_are_listed_before_typing_and_strangers_only_when_searched(
    logged_in_client, db_session, lan, minh
):
    friends.send_friend_request(db_session, lan.id, logged_in_client.user.id)
    friends.accept_friend_request(db_session, logged_in_client.user.id, lan.id)
    page = logged_in_client.get("/groups/new").text
    assert f'name="chosen" value="{lan.id}"' in page
    assert f'name="chosen" value="{minh.id}"' not in page

    url = "/groups/partials/people-for-new-group"
    found = logged_in_client.get(url, params={"person": "minh", "chosen": lan.id}).text
    assert f'value="{lan.id}" checked' in found and f'value="{minh.id}">' in found
    assert minh.email not in found
