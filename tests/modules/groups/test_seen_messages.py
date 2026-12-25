"""Ai đã xem tin: mỗi người một lần ở tin cuối họ đã xem, và trang đang mở tự biết."""

import pytest

from stoa_keep.modules.groups import conversations, seen, service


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


@pytest.fixture
def open_chat(db_session):
    """Mở cuộc trò chuyện như một người thật: ghi lần mở và đọc tới tin mới nhất."""

    def _open_chat(user, group_id: int) -> None:
        conversations.note_opened(db_session, user.id, group_id)
        group = service.get_group(db_session, user.id, group_id)
        service.read_latest_messages(db_session, user.id, group_id, group.last_revision)

    return _open_chat


def seen_names(session, viewer, group_id) -> dict[int, list[str]]:
    return {
        message_id: [person.name for person in people]
        for message_id, people in seen.list_seen_by(session, viewer.id, group_id).items()
    }


def test_a_person_is_shown_once_at_the_last_message_they_saw(
    db_session, viet, lan, group_id, open_chat
):
    service.send_message(db_session, viet.id, group_id, "Một")
    second = service.send_message(db_session, viet.id, group_id, "Hai").id
    open_chat(lan, group_id)
    third = service.send_message(db_session, viet.id, group_id, "Ba").id
    assert seen_names(db_session, viet, group_id) == {second: [lan.shown_name]}
    open_chat(lan, group_id)
    assert seen_names(db_session, viet, group_id) == {third: [lan.shown_name]}
    assert seen_names(db_session, lan, group_id) == {}  # không hiện chính mình


def test_member_who_never_opened_the_group_has_not_seen_anything(db_session, viet, lan):
    group_id = service.create_group(db_session, viet.id, "Đi chơi").id
    service.send_message(db_session, viet.id, group_id, "Chào")
    service.add_members(db_session, viet.id, group_id, [lan.id], None)
    assert seen_names(db_session, viet, group_id) == {}


def test_messages_hidden_from_a_new_member_are_not_shown_as_seen_by_them(
    db_session, viet, lan, open_chat
):
    group_id = service.create_group(db_session, viet.id, "Đi chơi").id
    service.send_message(db_session, viet.id, group_id, "Chuyện trước khi Lan vào")
    service.add_members(db_session, viet.id, group_id, [lan.id], 0)
    open_chat(lan, group_id)
    assert seen_names(db_session, viet, group_id) == {}


def test_position_at_a_message_hidden_from_the_viewer_is_left_out(
    db_session, make_user, viet, lan, group_id, open_chat
):
    service.send_message(db_session, viet.id, group_id, "Chuyện cũ")
    open_chat(lan, group_id)
    minh = make_user("minh@example.com")
    service.add_members(db_session, viet.id, group_id, [minh.id], 0)
    assert seen_names(db_session, minh, group_id) == {}


def test_nobody_is_shown_under_their_own_message(db_session, viet, lan, group_id, open_chat):
    service.send_message(db_session, lan.id, group_id, "Tin của Lan")
    open_chat(lan, group_id)
    assert seen_names(db_session, viet, group_id) == {}


def test_deleting_the_last_seen_message_moves_people_to_the_one_before(
    db_session, viet, lan, group_id, open_chat
):
    first = service.send_message(db_session, viet.id, group_id, "Một").id
    second = service.send_message(db_session, viet.id, group_id, "Hai").id
    open_chat(lan, group_id)
    service.delete_message(db_session, viet.id, group_id, second)
    assert seen_names(db_session, viet, group_id) == {first: [lan.shown_name]}


def test_large_group_shows_three_pictures_and_all_names_on_demand(
    db_session, logged_in_client, make_user, viet, group_id, open_chat
):
    people = [make_user(f"ban{number}@example.com") for number in range(5)]
    service.add_members(db_session, viet.id, group_id, [person.id for person in people], None)
    message_id = service.send_message(db_session, viet.id, group_id, "Chào cả nhà").id
    for person in people:
        open_chat(person, group_id)
    page = logged_in_client.get(f"/groups/{group_id}").text
    button, names = (
        page.split(f'id="seen-{message_id}"')[1].split("</li>\n", 1)[0].split("</button>", 1)
    )
    assert button.count('class="person-avatar"') == 3 and "+2" in button
    assert all(f"<span>{person.shown_name}</span>" in page for person in people)
    assert "5 người đã xem" in names


def test_open_page_learns_that_someone_has_seen_without_a_new_message(
    db_session, logged_in_client, viet, lan, group_id, open_chat
):
    message = service.send_message(db_session, viet.id, group_id, "Chào")
    address = f"/groups/{group_id}/partials/changes"
    known = {
        "after": message.created_revision,
        "seen": seen.seen_progress(db_session, viet.id, group_id),
    }
    assert logged_in_client.get(address, params=known).status_code == 204
    open_chat(lan, group_id)
    answer = logged_in_client.get(address, params=known)
    assert answer.headers["HX-Retarget"] == "#seen-cursor"
    assert f"innerHTML:#seen-{message.id}" in answer.text and lan.shown_name in answer.text
    # Trang tải từ trước khi có phần này không gửi `seen` và không có chỗ đặt cụm ảnh
    old_page = {"after": message.created_revision}
    assert logged_in_client.get(address, params=old_page).status_code == 204


def test_new_message_clears_old_pictures_and_updates_the_cursor(
    db_session, logged_in_client, viet, lan, group_id, open_chat
):
    first = service.send_message(db_session, viet.id, group_id, "Chào")
    open_chat(lan, group_id)
    service.send_message(db_session, lan.id, group_id, "Chào Việt")
    answer = logged_in_client.get(
        f"/groups/{group_id}/partials/changes", params={"after": first.created_revision}
    ).text
    assert 'hx-swap-oob="innerHTML:.message-seen"' in answer
    progress = seen.seen_progress(db_session, viet.id, group_id)
    assert f'name="seen" autocomplete="off" value="{progress}" hx-swap-oob="true"' in answer
