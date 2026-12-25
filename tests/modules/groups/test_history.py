"""Tìm tin nhắn và xem lại ảnh đã gửi trong một cuộc trò chuyện."""

from datetime import timedelta
from io import BytesIO

import pytest
from PIL import Image

from stoa_keep.core.clock import utc_now
from stoa_keep.modules.groups import service
from stoa_keep.modules.groups.history import list_photos, search_messages


@pytest.fixture
def viet(logged_in_client):
    return logged_in_client.user


@pytest.fixture
def lan(make_user):
    return make_user("lan@example.com")


@pytest.fixture
def group_id(db_session, viet) -> int:
    return service.create_group(db_session, viet.id, "Nhà mình").id


def picture() -> bytes:
    file = BytesIO()
    Image.new("RGB", (60, 40)).save(file, "PNG")
    return file.getvalue()


@pytest.mark.parametrize("words", ["lẩu", "LAU", "quán  lẩu"])
def test_search_ignores_accents_and_case(db_session, viet, group_id, words):
    wanted = service.send_message(db_session, viet.id, group_id, "Đặt quán lẩu nhé")
    service.send_message(db_session, viet.id, group_id, "Mình tới trễ")
    results = search_messages(db_session, viet.id, group_id, words)
    assert ([message.id for message in results.messages], results.next_before) == (
        [wanted.id],
        None,
    )


def test_search_needs_two_characters(db_session, viet, group_id):
    service.send_message(db_session, viet.id, group_id, "a b")
    assert search_messages(db_session, viet.id, group_id, " a ").messages == []


def test_search_skips_deleted_messages_and_activity_lines(db_session, viet, group_id):
    message = service.send_message(db_session, viet.id, group_id, "Ghim địa chỉ")
    service.toggle_pin(db_session, viet.id, group_id, message.id)
    assert len(search_messages(db_session, viet.id, group_id, "ghim").messages) == 1
    service.delete_message(db_session, viet.id, group_id, message.id)
    assert search_messages(db_session, viet.id, group_id, "ghim").messages == []


def test_new_member_cannot_find_messages_or_photos_from_before(db_session, viet, lan, group_id):
    service.send_message(db_session, viet.id, group_id, "Bí mật cũ", picture())
    service.add_members(db_session, viet.id, group_id, [lan.id], shared_days=0)
    assert search_messages(db_session, lan.id, group_id, "bi mat").messages == []
    assert list_photos(db_session, lan.id, group_id).messages == []


def test_search_and_photos_continue_with_older_ones(db_session, viet, group_id):
    sent_ids = [
        service.send_message(db_session, viet.id, group_id, f"Ảnh {number}", picture()).id
        for number in range(3)
    ]
    for find in (
        lambda before: search_messages(db_session, viet.id, group_id, "anh", before),
        lambda before: list_photos(db_session, viet.id, group_id, before),
    ):
        assert [message.id for message in find(None).messages] == sent_ids[::-1]
        assert [message.id for message in find(sent_ids[1]).messages] == [sent_ids[0]]


def test_pages_link_back_to_the_message(db_session, logged_in_client, viet, group_id):
    message = service.send_message(db_session, viet.id, group_id, "Đặt quán lẩu", picture())
    link = f'href="/groups/{group_id}?before={message.id + 1}#message-{message.id}"'
    assert link in logged_in_client.get(f"/groups/{group_id}/search?words=lau").text
    photos = logged_in_client.get(f"/groups/{group_id}/photos").text
    assert link in photos and f'src="/groups/{group_id}/images/' in photos
    info = logged_in_client.get(f"/groups/{group_id}/info").text
    assert f"/groups/{group_id}/search" in info and f"/groups/{group_id}/photos" in info


def test_more_than_thirty_photos_are_split_into_pages(db_session, viet, group_id):
    for number in range(31):
        minutes_ago = utc_now() - timedelta(minutes=60 - number)
        service.send_message(db_session, viet.id, group_id, "", picture(), now=minutes_ago)
    first_page = list_photos(db_session, viet.id, group_id)
    assert len(first_page.messages) == 30
    older = list_photos(db_session, viet.id, group_id, first_page.next_before)
    assert (len(older.messages), older.next_before) == (1, None)
