from datetime import UTC, datetime, timedelta

import pytest

from stoa_keep.core.clock import utc_now
from stoa_keep.modules.groups import conversations, friends, service
from stoa_keep.modules.groups.presence import Presence, describe_presence, list_presence

NOON = datetime(2026, 12, 25, 5, tzinfo=UTC)


@pytest.mark.parametrize(
    ("quiet_time", "is_active", "label"),
    [
        (timedelta(seconds=0), True, "Đang hoạt động"),
        (timedelta(minutes=2, seconds=59), True, "Đang hoạt động"),
        (timedelta(minutes=3), False, "Hoạt động 3 phút trước"),
        (timedelta(minutes=59, seconds=59), False, "Hoạt động 59 phút trước"),
        (timedelta(hours=1), False, "Hoạt động 1 giờ trước"),
        (timedelta(hours=23, minutes=59), False, "Hoạt động 23 giờ trước"),
        (timedelta(days=1), False, ""),
    ],
)
def test_presence_says_how_long_ago_someone_was_active(quiet_time, is_active, label):
    assert describe_presence(NOON - quiet_time, NOON) == Presence(is_active, label)


def test_presence_of_someone_who_never_logged_in_is_empty():
    assert describe_presence(None, NOON) == Presence(is_active=False, label="")


def test_only_people_in_a_shared_conversation_are_listed(db_session, make_user):
    viet, lan, minh, stranger = (
        make_user(f"{name}@example.com") for name in ("viet", "lan", "minh", "stranger")
    )
    for person in (viet, lan, minh, stranger):
        person.last_active_at = NOON
    db_session.commit()
    conversations.open_direct_chat(db_session, viet.id, lan.id)
    group_id = service.create_group(db_session, viet.id, "Nhà mình").id
    service.add_members(db_session, viet.id, group_id, [minh.id], None)

    active = Presence(is_active=True, label="Đang hoạt động")
    assert list_presence(db_session, viet.id, now=NOON) == {lan.id: active, minh.id: active}
    assert list_presence(db_session, lan.id, now=NOON) == {viet.id: active}
    assert list_presence(db_session, stranger.id, now=NOON) == {}


def test_friends_see_each_other_only_after_the_request_is_accepted(db_session, make_user):
    viet, lan = make_user("viet@example.com"), make_user("lan@example.com")
    friends.send_friend_request(db_session, viet.id, lan.id)
    assert list_presence(db_session, viet.id) == list_presence(db_session, lan.id) == {}
    friends.accept_friend_request(db_session, lan.id, viet.id)
    assert list(list_presence(db_session, viet.id)) == [lan.id]
    assert list(list_presence(db_session, lan.id)) == [viet.id]


def test_locked_account_never_looks_active(db_session, make_user):
    viet, lan = make_user("viet@example.com"), make_user("lan@example.com")
    conversations.open_direct_chat(db_session, viet.id, lan.id)
    lan.last_active_at = lan.locked_at = NOON
    db_session.commit()
    assert list_presence(db_session, viet.id, now=NOON) == {lan.id: Presence(False, "")}


def test_open_page_gets_the_latest_presence_for_every_place_it_is_shown(
    db_session, logged_in_client, make_user
):
    lan = make_user("lan@example.com")
    conversations.open_direct_chat(db_session, logged_in_client.user.id, lan.id)
    lan.last_active_at = utc_now()
    db_session.commit()
    updates = logged_in_client.get("/groups/partials/presence").text
    assert f"innerHTML:[data-presence-dot='{lan.id}']" in updates and "presence-dot" in updates
    assert f"innerHTML:[data-presence-line='{lan.id}']\">Đang hoạt động</div>" in updates

    lan.last_active_at = utc_now() - timedelta(minutes=5, seconds=10)
    db_session.commit()
    updates = logged_in_client.get("/groups/partials/presence").text
    assert "Hoạt động 5 phút trước" in updates and 'class="presence-dot"' not in updates


def test_chat_pages_show_who_is_active(db_session, logged_in_client, make_user):
    lan = make_user("lan@example.com")
    direct_id = conversations.open_direct_chat(db_session, logged_in_client.user.id, lan.id)
    service.send_message(db_session, lan.id, direct_id, "Chào")
    friends.send_friend_request(db_session, lan.id, logged_in_client.user.id)
    friends.accept_friend_request(db_session, logged_in_client.user.id, lan.id)
    lan.last_active_at = utc_now()
    db_session.commit()
    status = f'class="conversation-status" data-presence-line="{lan.id}">Đang hoạt động<'
    dot = f'data-presence-dot="{lan.id}"><span class="presence-dot">'
    for path in (f"/groups/{direct_id}", f"/groups/{direct_id}/partials/window"):
        page = logged_in_client.get(path).text
        assert status in page and dot in page and 'id="presence-updates"' in page
    for path in ("/groups/partials/list", "/groups/friends"):
        assert dot in logged_in_client.get(path).text


def test_hiding_my_status_works_both_ways(db_session, logged_in_client, make_user):
    viet, lan = logged_in_client.user, make_user("lan@example.com")
    conversations.open_direct_chat(db_session, viet.id, lan.id)
    viet.last_active_at = lan.last_active_at = NOON
    db_session.commit()
    hidden, active = Presence(False, ""), Presence(True, "Đang hoạt động")

    page = logged_in_client.post("/profile/activity-status").text  # bỏ chọn thì ô không được gửi
    assert 'name="shows_activity_status" value="true" aria' in page
    assert list_presence(db_session, lan.id, now=NOON) == {viet.id: hidden}
    assert list_presence(db_session, viet.id, now=NOON) == {lan.id: hidden}

    page = logged_in_client.post(
        "/profile/activity-status", data={"shows_activity_status": "true"}
    ).text
    assert 'name="shows_activity_status" value="true" checked' in page
    assert list_presence(db_session, lan.id, now=NOON) == {viet.id: active}
    assert list_presence(db_session, viet.id, now=NOON) == {lan.id: active}
