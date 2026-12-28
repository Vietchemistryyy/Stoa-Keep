"""Bố cục trang Chat: mở lại cuộc gần nhất, trang tin nhắn mới, vạch ngày, ai thấy ảnh đại diện."""

from datetime import timedelta
from io import BytesIO

import pytest
from PIL import Image

from stoa_keep.core.avatars import prepare_avatar, replace_avatar
from stoa_keep.core.clock import utc_now
from stoa_keep.modules.groups import conversations, friends, service


@pytest.fixture
def viet(logged_in_client):
    return logged_in_client.user


@pytest.fixture
def lan(make_user, db_session):
    """Người có ảnh đại diện."""
    lan = make_user("lan@example.com")
    picture = BytesIO()
    Image.new("RGB", (8, 8), "#c56a78").save(picture, "PNG")
    replace_avatar(db_session, lan, prepare_avatar(picture.getvalue()))
    db_session.commit()
    db_session.refresh(lan)
    return lan


@pytest.fixture
def group_id(db_session, viet, lan) -> int:
    group_id = service.create_group(db_session, viet.id, "Nhà mình").id
    service.add_members(db_session, viet.id, group_id, [lan.id], None)
    return group_id


def test_chat_resumes_the_conversation_opened_last(db_session, logged_in_client, viet, group_id):
    other_id = service.create_group(db_session, viet.id, "Đi chơi").id
    logged_in_client.get(f"/groups/{other_id}")
    logged_in_client.get(f"/groups/{group_id}")
    page = logged_in_client.get("/groups").text
    assert f'data-resumes-chat="/groups/{group_id}"' in page
    service.remove_member(db_session, viet.id, group_id, viet.id)
    page = logged_in_client.get("/groups").text
    assert f'data-resumes-chat="/groups/{other_id}"' in page


def test_first_visit_resumes_the_newest_conversation(logged_in_client, group_id):
    assert f'data-resumes-chat="/groups/{group_id}"' in logged_in_client.get("/groups").text


def test_searching_without_javascript_stays_on_the_list(logged_in_client, group_id):
    page = logged_in_client.get("/groups", params={"find": "nha"}).text
    assert "data-resumes-chat" not in page


def test_first_screen_has_no_group_form(logged_in_client):
    page = logged_in_client.get("/groups").text
    assert 'action="/groups"' in page  # ô tìm
    assert 'name="name"' not in page and 'href="/groups/new"' in page
    assert 'name="name"' in logged_in_client.get("/groups/new").text


def test_invalid_group_name_returns_to_the_new_conversation_page(logged_in_client):
    answer = logged_in_client.post("/groups", data={"name": " "})
    assert answer.status_code == 400 and 'id="new-conversation-title"' in answer.text


def test_people_to_message_are_found_by_name(logged_in_client, lan):
    found = logged_in_client.get("/groups/partials/people-to-message", params={"find": "la"}).text
    assert f'name="user_id" value="{lan.id}"' in found and lan.email not in found
    assert "/groups/avatars/" not in found  # chưa cùng cuộc trò chuyện nào


def test_favorites_come_before_newer_conversations(db_session, logged_in_client, viet, group_id):
    newer_id = service.create_group(db_session, viet.id, "Đi chơi").id
    conversations.toggle_favorite(db_session, viet.id, group_id)
    choices = logged_in_client.get("/groups/partials/list").text
    assert choices.index(f'href="/groups/{group_id}"') < choices.index(f'href="/groups/{newer_id}"')


def test_own_messages_show_my_name(db_session, logged_in_client, viet, group_id):
    message_id = service.send_message(db_session, viet.id, group_id, "Chào cả nhà").id
    page = logged_in_client.get(f"/groups/{group_id}").text
    own_message = page.split(f'id="message-{message_id}"')[1].split("</li>")[0]
    assert "<strong>viet</strong>" in own_message or f"<strong>{viet.shown_name}</strong>" in page


def test_each_day_starts_with_one_day_line(db_session, logged_in_client, viet, group_id):
    now = utc_now()
    for days_ago in (3, 1, 1, 0):
        service.send_message(
            db_session, viet.id, group_id, "Chào", now=now - timedelta(days=days_ago)
        )
    page = logged_in_client.get(f"/groups/{group_id}").text
    assert page.count(">Hôm qua</li>") == 1


# ---------- Ảnh đại diện ----------


def avatar_address(user) -> str:
    return f"/groups/avatars/{user.id}/{user.avatar_version}"


def test_people_in_the_same_conversation_see_each_others_avatars(logged_in_client, lan, group_id):
    assert avatar_address(lan) in logged_in_client.get(f"/groups/{group_id}").text
    answer = logged_in_client.get(avatar_address(lan))
    assert answer.status_code == 200 and answer.headers["content-type"] == "image/webp"


def test_strangers_cannot_see_an_avatar(logged_in_client, lan):
    assert logged_in_client.get(avatar_address(lan)).status_code == 404


def test_old_avatar_address_stops_working(logged_in_client, lan, group_id):
    assert logged_in_client.get(f"/groups/avatars/{lan.id}/anh-cu").status_code == 404


def test_friends_see_avatars_only_after_the_request_is_accepted(
    db_session, logged_in_client, viet, lan
):
    friends.send_friend_request(db_session, viet.id, lan.id)
    assert logged_in_client.get(avatar_address(lan)).status_code == 404
    friends.accept_friend_request(db_session, lan.id, viet.id)
    assert logged_in_client.get(avatar_address(lan)).status_code == 200
    assert avatar_address(lan) in logged_in_client.get("/groups/friends").text


def test_avatar_stays_next_to_messages_after_the_sender_leaves(
    db_session, logged_in_client, lan, group_id
):
    service.send_message(db_session, lan.id, group_id, "Tạm biệt")
    service.remove_member(db_session, lan.id, group_id, lan.id)
    assert logged_in_client.get(avatar_address(lan)).status_code == 200


def test_waiting_friend_requests_are_counted_on_the_friends_tab(
    db_session, logged_in_client, viet, lan
):
    friends.send_friend_request(db_session, lan.id, viet.id)
    tabs = logged_in_client.get("/groups").text.split('id="chat-tabs"')[1].split("</nav>")[0]
    assert '<span class="unread-count">1' in tabs


@pytest.mark.parametrize("path", ["", "/partials/window"])
def test_notices_have_a_strip_above_the_messages_so_they_do_not_cover_the_editor(
    logged_in_client, group_id, path
):
    page = logged_in_client.get(f"/groups/{group_id}{path}").text
    strip = page.index('data-notice="chat"')
    assert page.index('id="conversation-name"') < strip < page.index('id="conversation"')
    assert strip < page.index("data-connection-notice") < page.index('id="conversation"')


# ---------- Cột thông tin ----------


def info_column_tag(page: str) -> str:
    return page.split('<aside class="chat-page-info"')[1].split(">")[0]


def test_info_column_is_hidden_until_the_viewer_opens_it(logged_in_client, group_id):
    page = logged_in_client.get(f"/groups/{group_id}").text
    assert info_column_tag(page).endswith(" hidden")
    assert (
        page.count(f'href="/groups/{group_id}/info"') == 2
    )  # tên cuộc trò chuyện và nút thông tin


def test_info_column_is_open_when_a_form_inside_it_has_an_error(logged_in_client, group_id):
    answer = logged_in_client.post(f"/groups/{group_id}/name", data={"name": " "})
    assert answer.status_code == 400
    assert not info_column_tag(answer.text).endswith(" hidden")


def test_search_and_group_expenses_are_reachable_without_the_info_column(
    db_session, logged_in_client, viet, lan, group_id
):
    def header(conversation_id: int) -> str:
        page = logged_in_client.get(f"/groups/{conversation_id}").text
        return page.split('<header class="conversation-header">')[1].split("</header>")[0]

    assert f'href="/groups/{group_id}/search"' in header(group_id)
    assert f'href="/groups/{group_id}/expenses"' in header(group_id)
    direct_id = conversations.open_direct_chat(db_session, viet.id, lan.id)
    assert f'href="/groups/{direct_id}/search"' in header(direct_id)
    assert "/expenses" not in header(direct_id)


@pytest.mark.parametrize("address", ["/groups/{}", "/groups/{}/partials/window"])
def test_conversation_has_a_hidden_button_that_jumps_to_new_messages(
    logged_in_client, group_id, address
):
    page = logged_in_client.get(address.format(group_id)).text
    button = page.split('id="jump-to-latest"')[1].split("</button>")[0]
    assert button.split(">")[0].strip() == "hidden"  # group-chat.js cho hiện khi đã kéo lên xa
    assert "Về tin mới nhất" in button


def test_old_messages_page_links_to_the_latest_instead_of_jumping(
    db_session, logged_in_client, viet, group_id
):
    message_id = service.send_message(db_session, viet.id, group_id, "Tối nay ăn gì?").id
    page = logged_in_client.get(f"/groups/{group_id}", params={"before": message_id + 1}).text
    assert 'id="jump-to-latest"' not in page
    assert f'<a href="/groups/{group_id}" class="button button-quiet">Về tin mới nhất</a>' in page


def test_info_column_stays_below_the_account_menu(client):
    """Trang chat là một lớp riêng dưới đầu trang, z-index của các cột không vượt lên menu."""
    styles = client.get("/static/groups.css").text
    assert "\n.chat-page { position: relative; z-index: 0;" in styles
    header = client.get("/static/style.css").text.split("\n.site-header {")[1].split("}")[0]
    assert "z-index: 1;" in header


def test_chat_list_edge_can_be_dragged_on_every_chat_page(logged_in_client, group_id):
    for address in ["/groups", "/groups/new", f"/groups/{group_id}"]:
        page = logged_in_client.get(address).text
        assert 'role="separator"' in page and 'aria-controls="chat-list"' in page
        assert "chat-list-width.js" in page
