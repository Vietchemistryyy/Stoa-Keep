import pytest

from stoa_keep.modules.groups import conversations, router, service
from stoa_keep.modules.groups.message_push import new_message_push


@pytest.fixture
def binh(make_user):
    return make_user("binh@example.com")


@pytest.fixture
def lan(make_user):
    return make_user("lan@example.com")


@pytest.fixture
def group_id(db_session, binh, lan) -> int:
    group_id = service.create_group(db_session, binh.id, "Nhà mình").id
    service.add_members(db_session, binh.id, group_id, [lan.id], shared_days=None)
    return group_id


def test_group_message_tells_everyone_but_the_sender(db_session, binh, lan, group_id):
    message = service.send_message(db_session, binh.id, group_id, "Tối nay\năn gì?")
    recipient_ids, push = new_message_push(db_session, binh, message)
    assert recipient_ids == [lan.id]
    assert (push.key, push.title, push.body, push.path) == (
        f"group-{group_id}",
        "Nhà mình",
        "binh: Tối nay ăn gì?",
        f"/groups/{group_id}",
    )


def test_direct_message_is_titled_with_the_sender_and_long_text_is_cut(db_session, binh, lan):
    chat_id = conversations.open_direct_chat(db_session, binh.id, lan.id)
    message = service.send_message(db_session, binh.id, chat_id, "a" * 2000)
    recipient_ids, push = new_message_push(db_session, binh, message)
    assert (recipient_ids, push.title, len(push.body)) == ([lan.id], "binh", 140)


@pytest.mark.parametrize("path", ["messages", "partials/changes"])
def test_sending_from_the_page_pushes_to_the_others(
    db_session, logged_in_client, lan, monkeypatch, path
):
    pushes = []
    monkeypatch.setattr(router, "send_push", lambda *arguments: pushes.append(arguments))
    group_id = service.create_group(db_session, logged_in_client.user.id, "Nhà mình").id
    service.add_members(db_session, logged_in_client.user.id, group_id, [lan.id], shared_days=None)
    address = f"/groups/{group_id}/{path}"
    logged_in_client.post(address, data={"message": "", "after": 0})
    assert pushes == []  # tin lỗi thì không báo ai
    logged_in_client.post(address, data={"message": "Chào", "after": 0})
    [(recipient_ids, push)] = pushes
    assert (recipient_ids, push.body) == ([lan.id], "viet: Chào")
