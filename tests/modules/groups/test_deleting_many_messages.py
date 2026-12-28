import pytest

from stoa_keep.modules.groups import service


@pytest.fixture
def viet(logged_in_client):
    return logged_in_client.user


@pytest.fixture
def lan(make_user):
    return make_user("lan@example.com")


@pytest.fixture
def group_id(db_session, viet, lan) -> int:
    group_id = service.create_group(db_session, viet.id, "Nhà mình").id
    service.add_members(db_session, viet.id, group_id, [lan.id], None)
    return group_id


def shown_bodies(session, viewer, group_id) -> list[str]:
    page = service.read_older_messages(session, viewer.id, group_id, 10**9)
    return [
        message.body
        for message in page.messages
        if not message.is_activity and not message.is_deleted
    ]


def test_chosen_messages_are_recalled_for_everyone(
    db_session, logged_in_client, viet, lan, group_id
):
    chosen = [service.send_message(db_session, viet.id, group_id, body).id for body in "ab"]
    service.send_message(db_session, viet.id, group_id, "Ở lại")
    after = service.get_group(db_session, viet.id, group_id).last_revision
    changes = logged_in_client.post(
        f"/groups/{group_id}/partials/messages/delete",
        data={"message_ids": chosen, "after": after},
    ).text
    assert all(f'<li id="message-{item}" class="message is-deleted' in changes for item in chosen)
    assert changes.count("Tin nhắn đã thu hồi") == 2
    assert shown_bodies(db_session, lan, group_id) == ["Ở lại"]
    changed = service.list_changes(db_session, lan.id, group_id, after).changed_messages
    assert [message.id for message in changed if message.is_deleted] == chosen


def test_messages_of_others_and_of_other_groups_are_left_alone(db_session, viet, lan, group_id):
    own = service.send_message(db_session, viet.id, group_id, "Của Việt")
    other = service.send_message(db_session, lan.id, group_id, "Của Lan")
    second_id = service.create_group(db_session, viet.id, "Công ty").id
    elsewhere = service.send_message(db_session, viet.id, second_id, "Nơi khác")
    service.delete_messages(db_session, viet.id, group_id, [own.id, other.id, elsewhere.id])
    assert shown_bodies(db_session, viet, group_id) == ["Của Lan"]
    assert shown_bodies(db_session, viet, second_id) == ["Nơi khác"]


def test_nothing_of_mine_to_delete_is_not_found(db_session, viet, lan, group_id):
    other = service.send_message(db_session, lan.id, group_id, "Của Lan")
    with pytest.raises(service.MessageNotFoundError):
        service.delete_messages(db_session, viet.id, group_id, [other.id])


def test_deleting_without_choosing_any_message_is_not_found(logged_in_client, group_id):
    address = f"/groups/{group_id}/partials/messages/delete"
    assert logged_in_client.post(address, data={"after": 0}).status_code == 404
