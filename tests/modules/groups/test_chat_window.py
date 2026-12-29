import pytest

from stoa_keep.core.scene_schedule import SceneSchedule
from stoa_keep.modules.groups import service


@pytest.fixture
def friend(make_user):
    return make_user("ban@example.com")


@pytest.fixture
def group_id(db_session, logged_in_client, friend) -> int:
    """Người đang đăng nhập vừa được thêm vào nhóm và có một tin chưa đọc."""
    group_id = service.create_group(db_session, friend.id, "Nhà mình").id
    service.add_members(db_session, friend.id, group_id, [logged_in_client.user.id], None)
    service.send_message(db_session, friend.id, group_id, "Tối nay ăn gì?")
    return group_id


def test_other_pages_have_the_chat_window_but_the_chat_page_does_not(logged_in_client, group_id):
    """Trang Chat đã có cuộc trò chuyện lớn; thêm khung nhỏ thì trùng id."""
    for path in ["/", "/expenses", "/groups/emoji"]:
        assert 'id="chat-window"' in logged_in_client.get(path).text
    page = logged_in_client.get(f"/groups/{group_id}").text
    assert 'id="chat-window"' not in page
    assert f'data-shrinks-chat="/groups/{group_id}/partials/window"' in page


def test_window_lists_groups_without_marking_messages_read(logged_in_client, group_id):
    for _ in range(2):
        groups = logged_in_client.get("/groups/partials/window").text
        assert "Nhà mình" in groups and 'class="unread-count">2<' in groups


def test_opening_a_group_in_the_window_marks_its_messages_read(logged_in_client, group_id):
    conversation = logged_in_client.get(f"/groups/{group_id}/partials/window").text
    assert "Tối nay ăn gì?" in conversation
    assert 'id="message-form"' in conversation and "<html" not in conversation
    assert "unread-count" not in logged_in_client.get("/groups/partials/window").text


def test_window_without_any_conversation_offers_to_create_a_group(logged_in_client):
    assert 'href="/groups/new"' in logged_in_client.get("/groups/partials/window").text


def test_outsider_cannot_open_a_group_in_the_window(logged_in_client, db_session, friend):
    other_group = service.create_group(db_session, friend.id, "Nhóm riêng")
    response = logged_in_client.get(f"/groups/{other_group.id}/partials/window")
    assert response.status_code == 404 and "Nhóm riêng" not in response.text


def test_temporary_password_hides_the_chat_window(logged_in_client, db_session):
    user = logged_in_client.user
    user.must_change_password = True
    db_session.add(user)
    db_session.commit()
    assert 'id="chat-window"' not in logged_in_client.get("/password").text


def test_detached_window_has_only_the_chat_and_keeps_messages_unread(logged_in_client, group_id):
    for _ in range(2):
        page = logged_in_client.get("/groups/window").text
        assert 'data-window-address="/groups/partials/window"' in page
        assert "Nhà mình" in page and 'class="unread-count">2<' in page
    assert 'id="notification-menu"' in page  # danh sách cập nhật theo chuông
    assert 'class="site-nav"' not in page and "data-detaches-chat" not in page


def test_small_chat_window_gives_pinned_rows_space_to_messages(client):
    """Cửa sổ thấp mà các dải ghim giữ nguyên chỗ thì che hết tin và đẩy ô viết ra ngoài."""
    styles = client.get("/static/groups.css").text
    assert ".chat-window-panel { container: chat-panel / size;" in styles
    low_window = styles.split("@container chat-panel (max-height: 28rem) {")[1].split("\n}\n")[0]
    assert ".pinned-bills { display: none; }" in low_window
    lowest_window = styles.split("@container chat-panel (max-height: 20rem) {")[1].split("\n")[0]
    assert ".expense-strip, .pinned-messages { display: none; }" in lowest_window


def test_detached_window_looks_for_an_open_chat_tab_before_opening_one(client):
    """Mỗi lần bấm nút mở trang Chat mà mở một thẻ mới thì bấm liên tục ra rất nhiều thẻ."""
    script = client.get("/static/chat-window.js").text
    opening = script.split("async function showInTab(link) {")[1].split("\n  }\n")[0]
    before_new_tab = opening.split("window.open(link.href")[0]
    assert "[window.opener, lastTab]" in before_new_tab
    assert 'window.open("", openTab.name)' in before_new_tab
    assert 'channel.postMessage("find-chat-page")' in before_new_tab


def test_chat_can_be_detached_from_the_window_and_from_the_chat_page(logged_in_client, group_id):
    assert "data-detaches-chat" in logged_in_client.get("/expenses").text
    page = logged_in_client.get(f"/groups/{group_id}").text
    assert f'data-detaches-chat="/groups/{group_id}/partials/window"' in page


def test_swiping_messages_on_a_phone_can_scroll_the_whole_chat_page(client):
    """Khung tin mà giữ lại cú vuốt thì phần trang bị bàn phím che chỉ kéo được từ đầu trang."""
    styles = client.get("/static/groups.css").text
    phone_styles = styles.split("/* Điện thoại: mỗi lúc một phần.")[1].split("\n}\n")[0]
    assert (
        ".chat-page :is(.message-scroll, .expense-sheet-body) { overscroll-behavior: auto; }"
        in phone_styles
    )


def test_chat_page_reaches_both_edges_of_a_desktop_screen(client):
    styles = client.get("/static/groups.css").text
    assert ".page-body:has(.chat-page) { padding-inline: 0; padding-bottom: 0; }" in styles


def test_sent_photos_use_the_whole_width_of_the_chat_page(client):
    styles = client.get("/static/groups.css").text
    assert ".chat-page-info:has(.sent-photos) { width: 100%; }" in styles


def test_conversation_shows_the_scene_of_the_current_theme(logged_in_client, group_id):
    logged_in_client.cookies.set("stoa_scene_preview", "christmas")
    for path in [f"/groups/{group_id}", f"/groups/{group_id}/partials/window"]:
        page = logged_in_client.get(path).text
        scene = page.split('class="chat-scene" aria-hidden="true"')[1].split('role="log"')[0]
        assert 'href="#theme-particle"' in scene and 'class="fir"' in scene


def test_conversation_has_a_plain_scene_without_a_theme(logged_in_client, group_id, monkeypatch):
    monkeypatch.setattr(SceneSchedule, "theme_on", lambda schedule, day: None)
    page = logged_in_client.get(f"/groups/{group_id}/partials/window")
    assert page.status_code == 200
    assert 'class="scene-tree"' in page.text and "theme-particle" not in page.text
