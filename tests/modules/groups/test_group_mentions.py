import pytest

from stoa_keep.modules.groups import conversations, service
from stoa_keep.modules.groups.mentions import Mention, find_mentions


@pytest.fixture
def viet(logged_in_client):
    return logged_in_client.user


@pytest.fixture
def lan(db_session, make_user):
    user = make_user("lan@example.com")
    user.display_name = "Lan"
    db_session.commit()
    return user


@pytest.fixture
def lan_anh(db_session, make_user):
    user = make_user("lan-anh@example.com")
    user.display_name = "Lan Anh"
    db_session.commit()
    return user


@pytest.fixture
def group_id(db_session, viet, lan, lan_anh) -> int:
    """Nhóm ba người, ai cũng đã đọc hết."""
    group_id = service.create_group(db_session, viet.id, "Nhà mình").id
    service.add_members(db_session, viet.id, group_id, [lan.id, lan_anh.id], None)
    return group_id


def last_message(session, viewer, group_id):
    return service.read_older_messages(session, viewer.id, group_id, 10**9).messages[-1]


@pytest.mark.parametrize(
    ("body", "mentioned"),
    [
        ("@Lan ơi", {1: "Lan"}),
        ("@lan anh, xem nhé", {2: "Lan Anh"}),
        ("(@Lan) và @Lan Anh.", {1: "Lan", 2: "Lan Anh"}),
        ("@mọi người ăn tối", {1: "mọi người", 2: "mọi người"}),
        ("@Mọi người, nhất là @Lan", {1: "Lan", 2: "mọi người"}),
        ("viet@lan", {}),
        ("@Lana @Hoa", {}),
        ("Lan ơi", {}),
    ],
)
def test_names_after_an_at_sign_are_mentions(body, mentioned):
    assert find_mentions(body, {1: "Lan", 2: "Lan Anh"}) == mentioned


def test_mention_stands_out_and_is_marked_for_the_person(db_session, viet, lan, lan_anh, group_id):
    service.send_message(db_session, viet.id, group_id, "Nhờ @Lan Anh đặt bàn :yêu:")
    for viewer, is_me in [(lan, False), (lan_anh, True)]:
        message = last_message(db_session, viewer, group_id)
        assert message.mentions_me == is_me
        assert message.body_parts[:3] == ["Nhờ ", Mention("@Lan Anh", is_me), " đặt bàn "]


def test_mentioned_person_is_told_separately_until_reading(
    db_session, viet, lan, lan_anh, group_id
):
    for person in (lan, lan_anh):
        revision = service.get_group(db_session, person.id, group_id).last_revision
        service.read_latest_messages(db_session, person.id, group_id, revision)
    message = service.send_message(db_session, viet.id, group_id, "@Lan mua sữa nhé")
    details = [
        conversations.unread_notifications(db_session, person)[0].detail
        for person in (lan, lan_anh)
    ]
    assert details == ["Có người nhắc tới bạn, 1 tin chưa đọc", "1 tin chưa đọc"]
    assert conversations.list_conversations(db_session, lan.id)[0].mentions_me
    assert not conversations.list_conversations(db_session, lan_anh.id)[0].mentions_me

    service.read_latest_messages(db_session, lan.id, group_id, message.created_revision)
    assert not conversations.list_conversations(db_session, lan.id)[0].mentions_me


def test_deleted_message_no_longer_mentions_anyone(db_session, viet, lan, group_id):
    message = service.send_message(db_session, viet.id, group_id, "@Lan gửi nhầm")
    service.delete_message(db_session, viet.id, group_id, message.id)
    assert not conversations.list_conversations(db_session, lan.id)[0].mentions_me


def test_old_mention_survives_a_new_name(db_session, viet, lan, group_id):
    service.send_message(db_session, viet.id, group_id, "@Lan ơi")
    lan.display_name = "Hoa Lan"
    db_session.commit()
    assert last_message(db_session, lan, group_id).body_parts == [Mention("@Lan", True), " ơi"]


def test_only_current_members_can_be_mentioned(db_session, viet, lan, lan_anh, group_id):
    service.remove_member(db_session, viet.id, group_id, lan.id)
    service.send_message(db_session, viet.id, group_id, "@Lan còn đó không")
    assert last_message(db_session, viet, group_id).body_parts == ["@Lan còn đó không"]


def test_suggestions_list_other_members_only_in_groups(
    db_session, logged_in_client, viet, lan, group_id
):
    page = logged_in_client.get(f"/groups/{group_id}").text
    assert 'data-name="mọi người"' in page and 'data-name="Lan Anh"' in page
    assert f'data-name="{viet.shown_name}"' not in page
    direct_id = conversations.open_direct_chat(db_session, viet.id, lan.id)
    assert "data-name=" not in logged_in_client.get(f"/groups/{direct_id}").text


def test_mention_of_another_person_is_escaped_and_looks_like_plain_text(
    db_session, logged_in_client, lan, group_id
):
    lan.display_name = "<b>Lan"
    db_session.commit()
    page = logged_in_client.post(f"/groups/{group_id}/messages", data={"message": "@<b>Lan ơi"})
    assert '<p class="message-body">&lt;b&gt;Lan ơi</p>' in page.text


@pytest.mark.parametrize("name", ["viet", "mọi người"])
def test_mentioned_person_sees_the_name_highlighted_without_the_at_sign(
    db_session, logged_in_client, lan, name
):
    viet = logged_in_client.user
    group_id = service.create_group(db_session, lan.id, "Nhà mình").id
    service.add_members(db_session, lan.id, group_id, [viet.id], None)
    service.send_message(db_session, lan.id, group_id, f"Nhờ @{name} đặt bàn")
    page = logged_in_client.get(f"/groups/{group_id}").text
    assert f'Nhờ <strong class="mention">{name}</strong> đặt bàn' in page


def test_chat_list_shows_mentions_without_the_at_sign(db_session, logged_in_client, viet, group_id):
    service.send_message(db_session, viet.id, group_id, "@Lan Anh xem nhé")
    assert "Bạn: Lan Anh xem nhé" in logged_in_client.get("/groups/partials/list").text
