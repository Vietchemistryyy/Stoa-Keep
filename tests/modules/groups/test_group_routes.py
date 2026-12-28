import re

import pytest
from fastapi.testclient import TestClient

from stoa_keep.modules.groups import service
from stoa_keep.modules.groups.router import member_lookup_throttle


@pytest.fixture
def group_id(db_session, logged_in_client) -> int:
    return service.create_group(db_session, logged_in_client.user.id, "Nhà mình").id


@pytest.fixture
def friend(db_session, logged_in_client, group_id, make_user):
    """Một thành viên khác của nhóm, không đăng nhập trong test."""
    friend = make_user("ban@example.com")
    service.add_members(db_session, logged_in_client.user.id, group_id, [friend.id], None)
    return friend


def test_create_group_and_add_member_without_javascript(logged_in_client, make_user):
    make_user("ban@example.com")
    page = logged_in_client.post("/groups", data={"name": "Nhà mình"})
    assert "Nhà mình" in page.text and "1 người" in page.text
    page = logged_in_client.post(f"{page.url.path}/members", data={"person": "ban@example.com"})
    assert page.status_code == 200 and "2 người" in page.text


def test_form_problems_are_shown_next_to_the_field(logged_in_client, group_id):
    page = logged_in_client.post("/groups", data={"name": " "})
    assert page.status_code == 400 and "Bạn chưa đặt tên nhóm" in page.text
    page = logged_in_client.post(f"/groups/{group_id}/members", data={"person": "la@example.com"})
    assert page.status_code == 400 and "Chưa có tài khoản nào dùng email này" in page.text
    page = logged_in_client.post(f"/groups/{group_id}/messages", data={"message": "a" * 2001})
    assert page.status_code == 400 and "tối đa 2.000 ký tự" in page.text


def test_guessing_emails_is_limited(logged_in_client, group_id, friend):
    member_lookup_throttle.clear()
    url = f"/groups/{group_id}/members"
    for number in range(20):
        logged_in_client.post(url, data={"person": f"doan-{number}@example.com"})
    page = logged_in_client.post(url, data={"person": friend.email})
    member_lookup_throttle.clear()
    assert page.status_code == 400 and "sai quá nhiều email" in page.text


def test_message_text_is_escaped(logged_in_client, group_id):
    page = logged_in_client.post(
        f"/groups/{group_id}/messages", data={"message": "<script>alert(1)</script>"}
    )
    assert "&lt;script&gt;alert(1)" in page.text and "<script>alert" not in page.text


def test_browser_receives_only_new_changes(logged_in_client, group_id, friend, db_session):
    url = f"/groups/{group_id}/partials/changes"
    revision = service.get_group(db_session, friend.id, group_id).last_revision
    assert logged_in_client.get(url, params={"after": revision}).status_code == 204

    service.send_message(db_session, friend.id, group_id, "Tin của bạn")
    answer = logged_in_client.post(url, data={"after": revision, "message": "Tin của tôi"})
    assert re.findall(r'class="message-body">(.*?)<', answer.text) == ["Tin của bạn", "Tin của tôi"]
    assert f'name="after" autocomplete="off" value="{revision + 2}"' in answer.text
    assert logged_in_client.get(url, params={"after": revision + 2}).status_code == 204

    problem = logged_in_client.post(url, data={"after": revision + 2, "message": " "})
    assert problem.status_code == 400 and "Bạn chưa viết gì" in problem.text


def test_deleted_message_leaves_a_recalled_placeholder_on_open_pages(
    logged_in_client, group_id, db_session
):
    message = service.send_message(db_session, logged_in_client.user.id, group_id, "Gửi nhầm")
    response = logged_in_client.post(f"/groups/{group_id}/messages/{message.id}/delete")
    assert response.status_code == 200 and "Gửi nhầm" not in response.text
    changes = logged_in_client.get(
        f"/groups/{group_id}/partials/changes?after={message.created_revision}"
    )
    for page in (response.text, changes.text):
        assert page.count("Tin nhắn đã thu hồi") == 1
        assert f'id="message-{message.id}" class="message is-deleted' in page
        assert f'data-replies-to="{message.id}"' not in page
    assert 'hx-swap-oob="true"' in changes.text


def test_deleting_in_place_returns_only_the_placeholder(logged_in_client, group_id, db_session):
    message = service.send_message(db_session, logged_in_client.user.id, group_id, "Gửi nhầm")
    url = f"/groups/{group_id}/partials/messages/{message.id}/delete"
    placeholder = logged_in_client.post(url).text
    assert placeholder.count("<li") == 1 and "Tin nhắn đã thu hồi" in placeholder
    assert "Gửi nhầm" not in placeholder and "hx-swap-oob" not in placeholder
    assert logged_in_client.post(url).status_code == 404


def test_placeholder_stays_in_place_for_everyone(logged_in_client, group_id, db_session, friend):
    for body in ("Trước", "Gửi nhầm", "Sau"):
        service.send_message(db_session, friend.id, group_id, body)
    page = service.read_older_messages(db_session, friend.id, group_id, 10**9)
    service.delete_message(db_session, friend.id, group_id, page.messages[-2].id)
    page = service.read_older_messages(db_session, logged_in_client.user.id, group_id, 10**9)
    assert [(message.body, message.is_deleted) for message in page.messages[-3:]] == [
        ("Trước", False),
        ("", True),
        ("Sau", False),
    ]


def test_chat_list_says_the_last_message_was_recalled(
    logged_in_client, group_id, db_session, friend
):
    service.send_message(db_session, friend.id, group_id, "Tin trước đó")
    own = service.send_message(db_session, logged_in_client.user.id, group_id, "Gửi nhầm")
    service.delete_message(db_session, logged_in_client.user.id, group_id, own.id)
    assert "Bạn đã thu hồi một tin nhắn" in logged_in_client.get("/groups/partials/list").text

    message = service.send_message(db_session, friend.id, group_id, "Cũng gửi nhầm")
    service.delete_message(db_session, friend.id, group_id, message.id)
    chat_list = logged_in_client.get("/groups/partials/list").text
    assert f"{friend.shown_name} đã thu hồi một tin nhắn" in chat_list
    assert 'class="unread-count">1<' in chat_list  # chỉ còn "Tin trước đó"


def test_older_messages_page_and_partial(logged_in_client, group_id, db_session):
    first = service.send_message(db_session, logged_in_client.user.id, group_id, "Tin đầu")
    last = service.send_message(db_session, logged_in_client.user.id, group_id, "Tin cuối")
    for path in (
        f"/groups/{group_id}?before=",
        f"/groups/{group_id}/partials/older-messages?before=",
    ):
        page = logged_in_client.get(f"{path}{last.id}")
        assert f'id="message-{first.id}"' in page.text
        assert f'id="message-{last.id}"' not in page.text


def test_member_who_is_not_lead_cannot_manage_members(
    logged_in_client, group_id, friend, log_in, password
):
    with TestClient(logged_in_client.app, headers=logged_in_client.headers) as friend_client:
        friend_client.cookies.set("stoa_csrf", "csrf-token-for-tests")
        log_in(friend_client, friend.email, password)
        page = friend_client.get(f"/groups/{group_id}")
        assert "Thêm người" not in page.text and "Mời ra" not in page.text
        base = f"/groups/{group_id}/members"
        assert friend_client.post(base, data={"person": "a@example.com"}).status_code == 403
        lead_id = logged_in_client.user.id
        assert friend_client.post(f"{base}/{lead_id}/remove").status_code == 403
        left = friend_client.post(f"{base}/{friend.id}/remove")
        assert left.url.path == "/groups"
        assert friend_client.get(f"/groups/{group_id}").status_code == 404


def test_admin_cannot_open_a_group_they_are_not_in(
    logged_in_client, group_id, make_user, log_in, password, db_session
):
    admin = make_user("admin@example.com")
    admin.is_admin = True
    db_session.add(admin)
    db_session.commit()
    log_in(logged_in_client, admin.email, password)
    assert logged_in_client.get(f"/groups/{group_id}").status_code == 404
