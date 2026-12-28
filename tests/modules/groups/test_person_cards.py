"""Xem ai đã thả cảm xúc, và thẻ cá nhân mở từ ảnh đại diện trong chat."""

from io import BytesIO

import pytest
from PIL import Image

from stoa_keep.core.avatars import prepare_avatar, replace_avatar
from stoa_keep.modules.groups import conversations, friends, service
from stoa_keep.modules.groups.person_cards import get_person_card, list_reaction_people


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


def test_reaction_people_are_grouped_by_emoji(db_session, viet, lan, group_id):
    message = service.send_message(db_session, viet.id, group_id, "Ăn tối nhé")
    for user, emoji in ((lan, "yêu"), (viet, "yêu"), (lan, "thích")):
        service.toggle_reaction(db_session, user.id, group_id, message.id, emoji)
    love, like = list_reaction_people(db_session, viet.id, group_id, message.id)
    assert (love.emoji.name, love.is_mine) == ("yêu", True)
    assert [(person.name, person.is_viewer) for person in love.people] == [
        (lan.shown_name, False),
        (viet.shown_name, True),
    ]
    assert (like.emoji.name, like.is_mine, len(like.people)) == ("thích", False, 1)


def test_reaction_people_offer_joining_or_undoing(
    db_session, logged_in_client, viet, lan, group_id
):
    message = service.send_message(db_session, viet.id, group_id, "Ăn tối nhé")
    address = f"/groups/{group_id}/partials/messages/{message.id}/reaction-people"
    assert "không còn cảm xúc" in logged_in_client.get(address).text
    service.toggle_reaction(db_session, lan.id, group_id, message.id, "yêu")
    assert "Thả cùng" in logged_in_client.get(address).text
    service.toggle_reaction(db_session, viet.id, group_id, message.id, "yêu")
    assert "Bỏ cảm xúc" in logged_in_client.get(address).text
    assert address in logged_in_client.get(f"/groups/{group_id}").text


def test_person_card_follows_the_friendship(db_session, logged_in_client, viet, lan, group_id):
    address = f"/groups/{group_id}/partials/people/{lan.id}"
    card = logged_in_client.get(address).text
    assert "Nhắn riêng" in card and "Kết bạn</button>" in card and lan.email not in card
    assert "Đang chờ đồng ý" in logged_in_client.post(f"{address}/friend").text
    assert "Bạn đã gửi lời mời" in logged_in_client.post(f"{address}/friend").text
    friends.accept_friend_request(db_session, lan.id, viet.id)
    assert "<p>Bạn bè</p>" in logged_in_client.get(address).text


def test_answering_a_friend_request_from_the_card(
    db_session, logged_in_client, viet, lan, group_id
):
    friends.send_friend_request(db_session, lan.id, viet.id)
    address = f"/groups/{group_id}/partials/people/{lan.id}"
    assert "Đồng ý kết bạn" in logged_in_client.get(address).text
    assert "<p>Bạn bè</p>" in logged_in_client.post(f"{address}/friend").text


def test_own_card_leads_to_the_profile(logged_in_client, viet, group_id):
    card = logged_in_client.get(f"/groups/{group_id}/partials/people/{viet.id}").text
    assert 'href="/profile"' in card and "Nhắn riêng" not in card


def test_card_in_a_direct_chat_has_no_message_button(db_session, logged_in_client, viet, lan):
    direct_id = conversations.open_direct_chat(db_session, viet.id, lan.id)
    card = logged_in_client.get(f"/groups/{direct_id}/partials/people/{lan.id}").text
    assert "Kết bạn" in card and "Nhắn riêng" not in card


def test_card_remains_for_a_former_member_with_messages(db_session, viet, lan, group_id):
    service.send_message(db_session, lan.id, group_id, "Tạm biệt")
    service.remove_member(db_session, lan.id, group_id, lan.id)
    assert not get_person_card(db_session, viet.id, group_id, lan.id).is_member


def test_card_remains_for_a_former_member_who_was_only_mentioned(db_session, viet, lan, group_id):
    service.send_message(db_session, viet.id, group_id, f"@{lan.shown_name} ơi")
    service.remove_member(db_session, viet.id, group_id, lan.id)
    assert not get_person_card(db_session, viet.id, group_id, lan.id).is_member


def test_card_of_someone_outside_the_group_is_not_found(logged_in_client, make_user, group_id):
    outsider = make_user("hoa@example.com")
    address = f"/groups/{group_id}/partials/people/{outsider.id}"
    assert logged_in_client.get(address).status_code == 404
    assert logged_in_client.post(f"{address}/friend").status_code == 404


def test_person_avatar_opens_large_wherever_the_person_is_shown(
    db_session, logged_in_client, viet, lan, group_id
):
    chat_id = conversations.open_direct_chat(db_session, viet.id, lan.id)
    friends.send_friend_request(db_session, viet.id, lan.id)
    friends.accept_friend_request(db_session, lan.id, viet.id)
    addresses = (
        f"/groups/{group_id}/partials/people/{lan.id}",
        f"/groups/{chat_id}/info",
        "/groups/friends",
    )
    for address in addresses:
        assert "Xem ảnh của lan" not in logged_in_client.get(address).text, address

    picture = BytesIO()
    Image.new("RGB", (60, 60), "red").save(picture, "PNG")
    replace_avatar(db_session, lan, prepare_avatar(picture.getvalue()))
    db_session.commit()
    link = f'<a href="/groups/avatars/{lan.id}/{lan.avatar_version}" class="opens-avatar"'
    for address in addresses:
        page = logged_in_client.get(address).text
        assert link in page and 'data-opens-photo="Ảnh đại diện của lan"' in page, address
